# Änderungen

Neueste Version oben. Versionen heißen ab Dezember 2026 **JJJJ.MM.Nr** – Jahr, Monat und laufende Nummer im Monat (z. B. 2026.12.5, 2026.12.6, im Januar 2027.1.1). Der Abschnitt einer Version erscheint automatisch als Release-Text auf GitHub und damit im Update-Dialog von Home Assistant (HACS).

## 2027.1.19 – 2. Januar 2027

- Zu tun: Kommt dieselbe Meldung mehrmals (z. B. 14× „Neues Gerät im Netz“), steht sie jetzt als eine Zeile mit Anzahl da („Neues Gerät im Netz (14)“ mit den ersten Geräten) – bisher erschien nur die erste, und nach „Als Ticket“ rückte die nächste nach, als wäre nichts passiert. „Als Ticket“ und „Ausblenden“ gelten für alle zusammen; antippen öffnet die Netzwerk-Liste.
- Zu tun: Meldungen zu einem Ticket („Ticket wieder offen“) stehen nur noch in der Wartung, nicht mehr unter „Zu tun“ – das Ticket wird dort verfolgt.

## 2027.1.18 – 1. Januar 2027

- **Tablet nachts neu laden:** Im Tabletmodus startet Hauswerk einmal pro Nacht neu (Standard 3 Uhr, einstellbar unter Hauswerk › Tabletmodus › „Nachts neu laden“; Aus/2–5 Uhr) – nur wenn 10 Minuten niemand bedient hat. In Fully startet die ganze App neu, sonst lädt die Seite neu. Gibt Speicher frei, den der Browser über Tage ansammelt.
- **Automatische Codeprüfung:** Jede Änderung wird jetzt zusätzlich mit ruff (Python) und ESLint (Panel) geprüft – unbekannte Namen, doppelte Funktionen und Schlüssel, toter Code. Vier ungenutzte Importe entfernt.
- **Vorschau mit echten Daten:** Neue Aktion „Vorschau-Daten (Entwicklung)“ (`hauswerk.vorschau_daten`, nur lesen, nur für Administratoren) liefert einen Schnappschuss von allem, was das Panel zeigt – ohne E-Mail-, IP- und MAC-Adressen, Token und Koordinaten. Damit lassen sich Änderungen vor dem Veröffentlichen mit den echten Räumen, Geräten und Werten prüfen; die Entwickler-Vorschau öffnet ihn mit `?snap=…`.

## 2027.1.17 – 1. Januar 2027

Prüfung von Code und Darstellung:
- Heizwerk: Räume ohne Thermostat zeigten statt ihrer Kachel nichts bzw. „[object Object]“ – zwei Funktionen hatten denselben Namen, die spätere überschrieb die frühere. Behoben; ein Test verhindert doppelte Namen künftig.
- Startseite: Die Wartungskachel konnte abstürzen, wenn es weder Aufgaben noch Meldungen gab (unbekannte Variable). Behoben.
- Doppelte Hilfsfunktion für den Raum einer Entität entfernt (gleiches Verhalten).
- Alle Seiten auf Handy, Tablet und Computer durchgesehen: keine Überläufe, keine „undefined/NaN“-Texte, keine Fehler in der Konsole.

## 2027.1.16 – 1. Januar 2027

- Putzwerk: Die Garage auf dem Grundriss zeigt ihre Öffnung – offene Seite zum nächsten Raum (dorthin fährt der Roboter hinaus), in der Garage schaut der Roboter zur Öffnung.

## 2027.1.15 – 1. Januar 2027

- Neue Aktion „Grundriss nach Plan (Putzwerk)“ (`hauswerk.grundriss_nach_plan`): setzt den genauen Grundriss einer Karte – je Raum ein oder mehrere Rechtecke in Roboter-Koordinaten – oder entfernt ihn wieder.

## 2027.1.14 – 1. Januar 2027

- Putzwerk: „Grundriss nach Plan“ – ein genauer Grundriss der Außenwände (je Raum ein oder mehrere Rechtecke, z. B. eine Küche in L-Form) hat Vorrang vor den Kacheln aus dem Kartenbild. Räume aus mehreren Rechtecken werden als ein Umriss gezeichnet. Station und Fahrstrecke bleiben aus den Kartendaten.

## 2027.1.13 – 1. Januar 2027

- Putzwerk: Kacheln des Grundrisses passen jetzt zum Kartenbild. Geprüft am echten Kartenbild: Die Fahrspur im Bild (gleiches Blau wie das Esszimmer) verdeckte Küche und Anbau fast ganz, und graue Wände zählten als Raumfarbe – dadurch waren Räume verwechselt oder abgeschnitten. Jetzt zählen nur kräftige Farben, jede Farbe gehört nur einem Raum, und die Fahrspur aus den Kartendaten wird ausgeblendet; die Fläche darunter gehört zum Raum.
- Die Station steht, wo sie laut Kartendaten steht (rechts am Anbau); mit Kacheln aus dem Kartenbild wird kein Raum mehr vor ihr gekürzt.

## 2027.1.12 – 1. Januar 2027

- Putzwerk: Kacheln des Grundrisses korrigiert – die Farbe jedes Raums im Kartenbild wird wieder so bestimmt wie in 2027.1.7 (dort passten die Raumformen). 2027.1.11 hatte Räume verwechselt bzw. abgeschnitten (z. B. die Küche ohne ihren Teil nach unten). Die Kacheln werden nach dem Update neu berechnet.

## 2027.1.11 – 1. Januar 2027

- Putzwerk: Grundriss im Stil „Kacheln“ – je Raum ein Rechteck um seine echte Fläche aus dem Kartenbild (z. B. „Robiboter EG_custom“ mit Kalibrierpunkten). Lage und Größe entsprechen dem Grundriss des Roboters, freie Flächen bleiben frei; die Lücken werden nicht mehr aufgefüllt.
- Ohne Kartenbild mit Raumfarben bleibt es beim bisherigen Grundriss nach den Angaben des Roboters.

## 2027.1.10 – 1. Januar 2027

- Putzwerk: Die Fahrstrecke auf dem Grundriss ist vereinfacht – statt jeder einzelnen Bahn eine grobe Linie durch die Räume (Raster 80 cm, jede Stelle nur einmal), damit der Grundriss übersichtlich bleibt.
- Putzwerk: Ein Raum, der über die Station reicht, endet von unten her kurz davor – der Anbau reicht so nur noch bis kurz vor die Garage.

## 2027.1.9 – 1. Januar 2027

- Zurück auf den Stand von 2027.1.6: Putzwerk-Grundriss wieder mit Rechtecken nach den Angaben des Roboters, Station und Fahrstrecke aus den Kartendaten. Die Auswertung des Kartenbilds aus 2027.1.7 und 2027.1.8 (Raumformen, angeglichene Rechtecke, Garage als Schrank) ist wieder entfernt.

## 2027.1.8 – 1. Januar 2027

- Putzwerk: Der Grundriss ist wieder rechteckig wie zuvor, aber an das Kartenbild angeglichen: Je Raum nimmt Hauswerk das Rechteck, das seine echte Form am besten trifft (eigene Fläche darin, möglichst wenig fremde) – statt des zu großen Umrisses, den der Roboter meldet. Zipfel und Durchgänge fallen weg.
- Lücken werden nur noch bis etwa 70 cm geschlossen (Wände, Fugen); echte Freiflächen – etwa neben dem Anbau – bleiben frei.
- Die Garage steht als Schrank um die Station, mit Tür zum nächsten Raum (offen bzw. zu wie die Garage).

## 2027.1.7 – 1. Januar 2027

- Putzwerk: Der Grundriss zeigt die echten Raumformen aus dem Kartenbild statt Rechtecke – L-Formen, Nischen und Inseln wie auf der Karte des Roboters. Hauswerk liest dazu die Farbe jedes Raums im Kartenbild (z. B. „Robiboter EG_custom“ mit Kalibrierpunkten) und zeichnet den Umriss auf 10 cm genau. Neu berechnet wird nur, wenn sich das Kartenbild ändert.
- Die Beschriftung steht an der Stelle des Raums mit dem meisten Platz. Räume ohne erkennbare Form bleiben Rechtecke.

## 2027.1.6 – 1. Januar 2027

**Putzwerk: Station und Fahrstrecke aus dem Kartenbild**
- Der Grundriss übernimmt aus den Kartendaten der Roborock-Integration den Standort der Station und die echte Fahrstrecke der letzten Fahrt (unterwegs live, mit dem Roboter an seiner Position).
- Steht die Station außerhalb der Räume (z. B. in der Garage), wird der Ausschnitt entsprechend erweitert.
- „Station einzeichnen“ (Raum wählen) gibt es nur noch, wenn die Integration keine Kartendaten liefert.

**Startseite: Meldungen als Ticket**
- Jede Meldung unter „Zu tun“ hat einen Ticket-Knopf (im Fenster der Meldung: „Als Ticket“). Sie wandert damit in die Wartung und verschwindet aus „Zu tun“.
- Erledigt wird das Ticket in der Wartung; dann verschwindet auch die Meldung – besteht das Problem weiter, meldet das Modul es neu.
- Am Handy zeigen „Ticket“ und „Ausblenden“ nur ihr Symbol, damit der Text Platz hat.

## 2027.1.5 – 1. Januar 2027

- Zu tun: Eine fällige Wartung steht nur noch einmal in der Liste – als Aufgabe mit „Erledigt“, nicht zusätzlich als Nachricht „Wartung fällig“.
- Zu tun: Ist für einen Punkt schon ein Ticket angelegt, erscheint er nicht mehr unter „Zu tun“ (Startseite, Leiste, Fenster). Das Ticket steht weiter in der Wartung und ihrer Kachel.
- Wachwerk: „Niemand zu Hause – noch offen“ verschwindet, sobald alles zu bzw. aus ist oder jemand heimkommt. Bis dahin steht nur noch drin, was weiterhin offen bzw. an ist.
- Putzwerk: Die Station auf dem Grundriss steht jetzt in dem Raum, den du festlegst („Station einzeichnen“ unter dem Grundriss). In der Station meldet der Roboter nur den letzten Raum – daher wird ohne Angabe keine Station eingezeichnet.

## 2027.1.4 – 1. Januar 2027

- Putzwerk: Garage öffnet jetzt auch bei der Raumreinigung rechtzeitig zur Rückfahrt. Der Roboter meldet dabei bis zur Ankunft „saugt“; die Rückfahrt wird jetzt am neuen Reinigungsende bzw. am Status („fährt zurück“) erkannt.
- Putzwerk: Ist das Tor zur Rückfahrt offen, schließt es nicht mehr zwischendurch („nach dem Ausfahren“).
- Putzwerk: In der Station schließt das Tor erst, wenn Absaugen und Nachjustieren vorbei sind.

## 2027.1.3 – 1. Januar 2027

**Putzwerk: Grundriss mit Roboter auf einer Seite**
- „Räume“ und „Roboter“ sind jetzt eine Seite „Grundriss“: links der Grundriss, rechts der gezeichnete Roboter.
- Auf dem Grundriss: der Roboter im Raum, in dem er gerade saugt – bzw. seine Station in dem Raum, den er in der Station meldet – und die letzte Fahrt als gestrichelte Linie durch die Räume (beim Saugen: die schon gereinigten, die Linie läuft).
- Der Roboter im Hauswerk-Stil mit Werten an Linien: Akku, Haupt- und Seitenbürste, Filter, Sensoren, Mopp und Wassertank. Fällige Teile rot, antippen führt zur Wartung. Darunter Saugstärke, Wisch-Einstellungen und die Garage.
- Räume wählen wie bisher durch Antippen auf dem Grundriss, „Fällige wählen“ und „Reinigen“ darunter. Auf dem Tablet ohne die Raum-Kacheln (der Grundriss zeigt alles), am Handy und am Computer stehen sie weiter darunter.

## 2027.1.2 – 1. Januar 2027

- Kraftwerk › Berichte › Jahr: in den ersten zwei Januarwochen die abgeschlossene Jahresbilanz des Vorjahres (Solar, Verbrauch, autark, Vorteil) statt eines fast leeren neuen Jahres.
- Tablet-Raster: Karten konnten beim erneuten Einpassen kurz auf 0 schrumpfen und fehlten dann („Beetwerk“ sprang zwischen zwei Aufteilungen hin und her). Jetzt bleibt die Aufteilung stabil.

## 2027.1.1 – 1. Januar 2027

**Jahresrückblick**
- Autark stimmt jetzt: Anteil des Verbrauchs im Haus, der nicht aus dem Netz kam (Netzbezug, Solar, Einspeisung und Akku). Bisher kam der Netzbezug in der neuen Form des Energie-Dashboards (ab Home Assistant 2025) nicht an – daher „100 % autark“.
- Größte Verbraucher mit den Namen aus dem Energie-Dashboard (z. B. „Geschirrspüler“ statt des Sensornamens) und richtig in kWh – Steckdosen, die in Wh zählen, wurden bisher als kWh gelesen.

## 2026.12.220 – 31. Dezember 2026

- Tablet, Druckwerk: Das Kamerabild füllt jetzt die ganze Kachel (Breite und Höhe aus dem Raster) statt nur eines schmalen Streifens.

## 2026.12.219 – 31. Dezember 2026

- Tablet, Kraftwerk › Geräte: „Bereit“ entfällt – laufende und fertige Geräte stehen links als Kachel. „Verbraucher jetzt“ bekommt den freien Platz und zeigt ganze Zeilen, der Rest hinter „+N mehr“.
- „Steuern“ auf dem Tablet ohne Erklärtext – eine Rasterzeile kleiner.

## 2026.12.218 – 31. Dezember 2026

- Offene Fenster sind kein „Zu tun“ mehr: „Fenster offen“, „Fenster lange offen“ und „Fenster schließen“ zählen nicht mehr am Symbol, auf der Startseite und in der Leiste. Heizwerk zeigt offene Fenster weiter auf seiner Seite und regelt sie selbst (Fensterpause); die Nachrichten aufs Handy bleiben wie eingestellt.
- Weiter als Alarm: Regen bei offenem Fenster und „Fenster offen – sehr kalt“.

## 2026.12.217 – 31. Dezember 2026

- „Zu tun“ antippen: Hauswerk wechselt ins Modul und öffnet dort gleich das passende Fenster – bei Geräten im Netz das Gerät selbst (IP, Netz, „Kenne ich“), sonst die Meldung mit Einzelheiten.
- Das Fenster zeigt jetzt mehr: betroffenes Gerät mit Zustand und seit wann, wann gemeldet, bei Wartung Gerät, Raum, fällig am, Rest in %, wie oft und zuletzt erledigt – dazu „Was tun?“ und „Erledigt“ bzw. „Ausblenden“.

## 2026.12.216 – 30. Dezember 2026

- „Zu tun“: Eine Zeile antippen öffnet jetzt ein Fenster mit den Einzelheiten statt gleich ins Modul zu springen – was los ist (ganzer Text), seit wann, Raum bzw. Intervall und „Was tun?“ mit einem kurzen Rat (z. B. Leuchte: Strom und Funk prüfen; neues Gerät: „Kenne ich“ oder in der FRITZ!Box sperren; Wartung: Teil wechseln, dann „Erledigt“).
- Von dort direkt: „Erledigt“ (Wartung) bzw. „Ausblenden“, „Kenne ich“ bei neuen Geräten – oder „Ansehen“, das genau an die Stelle im Modul springt (Gerät, Raum, Leuchte, Wartung).
- Gilt für die Startseite, die „Zu tun“-Zeile in den Modulen und die Liste „alle“.

## 2026.12.215 – 30. Dezember 2026

- Startseite „Zu tun“: Bei Wartungsaufgaben erledigt „Erledigt“ die Aufgabe jetzt wirklich – wie unter Wartung: Zähler im Gerät zurück (z. B. Druckstunden, Bürsten), Eintrag im Verlauf, das Intervall beginnt neu. Aufgaben mit Messwert oder Fachbetrieb öffnen dafür das Fenster „Erledigt“.
- Bei Störungen und Meldungen heißt der Knopf jetzt „Ausblenden“: für alle Geräte bis Mitternacht, danach wieder da, wenn es dann noch so ist.

## 2026.12.214 – 30. Dezember 2026

- „Zu tun“: Drucker-Wartung (z. B. „Führungsstangen reinigen und ölen“) stand doppelt – einmal als Aufgabe unter Wartung und einmal als alte Meldung aus Version 2026.12.210 (noch mit dem früheren Druckernamen). Solche alten Einträge werden jetzt entfernt; Wartung aus den Modulen steht nur noch einmal.

## 2026.12.213 – 30. Dezember 2026

- Bildschirmschoner: nur noch Alarm – unter der Uhr und an den Modul-Logos, tags und nachts. „Zu tun“ und Hinweise stehen in den Modulen. Die Einstellung „Unter der Uhr“ hat dafür nur noch „Höchstens … Zeilen“.

## 2026.12.212 – 30. Dezember 2026

- Übernimmt Wartung eine Meldung als Aufgabe („Heizkörper bleibt kalt“ → „Heizkörper entlüften“, „Kühlschrank braucht mehr Strom“ → „abtauen, Dichtung prüfen“, „Boden wurde nicht feuchter“ → „Bewässerung prüfen“), zählt sie nur noch bei Wartung. Im Modul steht der Verweis „Wartung fällig ›“. Alarme zählen weiter im Modul.
- „Bewässerung winterfest machen“ entfällt, wenn Beetwerk schon „Gartenleitung entleeren“ führt – keine doppelte Winter-Aufgabe.

## 2026.12.211 – 30. Dezember 2026

**Wartung als Sammelstelle (Konzept Schritt 5)**
- Alles Planbare aus den Modulen steht als Aufgabe unter Wartung und zählt nur dort. Im Modul steht ein Verweis „1 Wartung fällig ›“ in der „Zu tun“-Leiste – ohne eigene Zahl am Modul-Symbol.
- Neu aus den Modulen, mit festem Intervall: Therme Jahreswartung, Rauchmelder prüfen (DIN 14676), Backup zurückspielen testen, Bewässerung winterfest machen (15. Oktober), AMS-Trockenmittel wechseln, und für Haushaltsgeräte aus Kraftwerk › Geräte: Trommelreinigung der Waschmaschine, Filter des Geschirrspülers, Flusensieb des Trockners. Nur für eingerichtete Teile – und nicht, wenn es dafür schon eine eigene Aufgabe gibt.
- Neue Aufgaben sind zuerst nach 30 Tagen fällig; „Erledigt“ startet das Intervall. „Wie oft?“ ändert das Intervall je Aufgabe, „Nicht mehr anzeigen“ blendet sie aus.
- Jede Aufgabe unter Wartung zeigt das Logo des Moduls, aus dem sie kommt (Saugroboter-Bürsten, Mähermesser, Druckwerk, Rollläden, Entlüften …).
- Nachrichten zu Mähermessern, Verschleiß und Drucker-Wartung zählen nicht mehr zusätzlich im Modul; „AMS zu feucht“ zählt bei Wartung.

## 2026.12.210 – 30. Dezember 2026

**Module melden selbst (Konzept Schritt 3)**
- Hauswerk führt jetzt im Server eine Meldungsliste: Jedes offene Problem steht dort genau einmal (feste Kennung) und verschwindet von selbst, wenn die Ursache weg ist. Das gilt auch dann, wenn die Benachrichtigung dazu aus ist oder nur ins Protokoll geht – „Zu tun“ ist für alle gleich, Benachrichtigungen sind persönlich.
- Reine Mitteilungen und Ereignisse (fertig, Tipps, „Internet war 12 Min. weg“, „Strom wieder da“) sind keine offene Meldung.
- Netzwerk meldet selbst: Internet weg, Gerät im falschen Netz, Backup fehlgeschlagen bzw. nicht angekommen, neue Geräte, NAS, Funk. Die Karte „Zu tun“ der Netzwerk-Seite zeigt genau diese Punkte (mit „Kenne ich“ und „Aufwecken“), Hinweise wie schwache Verbindungen darunter ohne Zahl.
- Wachwerk hat jetzt auch die gemeinsame „Zu tun“-Leiste unter den Reitern.

**Wer erfährt was (Konzept Schritt 4)**
- Benachrichtigungen › Empfänger: je Empfänger „Stufe“ (Alles, Ab Zu tun, Nur Alarm), „Module“ und „Wo“ (Immer, nur zu Hause, nur unterwegs – mit Person). Alarm kommt immer. „Gerät fertig“ richtet sich weiter nach der Auswahl am Gerät.
- Die bisherigen Anlässe bleiben als Feineinstellung; ohne Regel ändert sich nichts. Was eine Regel zurückhält, steht im Protokoll.

## 2026.12.209 – 30. Dezember 2026

**Eine Liste für „Zu tun“ (Konzept Schritt 1+2)**
- Modul-Symbol, Startseiten-Kachel, „Zu tun“-Leiste im Modul, Bildschirmschoner und Glocke lesen jetzt dieselbe Meldungsliste – die Zahlen stimmen überall überein.
- Stufen: Alarm (rote Zahl), Zu tun (orange Zahl), Läuft (blauer Punkt). Hinweise wie Vorschläge oder Raumklima stehen nur noch auf der Modulseite.
- „Gerät fertig“ ist nur noch eine Benachrichtigung, keine offene Meldung.
- Offene Wartungs-Tickets zählen als „Zu tun“ bei Wartung.
- Quittieren gilt für alle im Haus (mit Name).
- Bildschirmschoner: nachts nur Alarm. Einstellung „Unter der Uhr“ vereinfacht (Bereiche und Höchstzahl).
- Startseiten-Kacheln zeigen die Zahl wie das Modul-Symbol.

## 2026.12.208 – 30. Dezember 2026

- Kraftwerk › Geräte: Die Restdauer-Entität bestimmt jetzt auch Laufen und Ende. Solange das Gerät ein Programmende in der Zukunft meldet, gilt es als laufend – auch in stromlosen Pausen (z. B. Trocknen beim Geschirrspüler). Verschwindet die Endzeit (Siemens/Home Connect meldet sie nur während des Programms), ist das Gerät sofort fertig und meldet sich. „Nicht verfügbar“ in Ruhe ist normal und stört nicht.

## 2026.12.207 – 30. Dezember 2026

- Kraftwerk › Geräte: Hat ein Gerät eine Restdauer-Entität, gibt es keine Lernphase mehr – kein „Lernphase 0 von 3“, keine Lern-Punkte, und die Fertigmeldung wartet nicht vorsichtig länger. Anzeige „Restdauer kommt vom Gerät“, solange das Gerät noch keine Zeit meldet.

## 2026.12.206 – 30. Dezember 2026

- Putzwerk: „Rausfahren“ hält den Roboter jetzt nach einer festen Zeit ab dem Startbefehl an – Standard 11 Sekunden (Abdocken inklusive), einstellbar 3–60 Sek. unter Einstellungen › Putzwerk › Saugroboter. Vorher zählte die Zeit erst ab dem Abdocken plus 8 Sek. Puffer, dadurch hielt er je nach Abdocken unterschiedlich weit draußen.
- Kraftwerk › Geräte: neue optionale **Restdauer-Entität** je Gerät (unter „Weitere Sensoren“) – Restzeit in Minuten/Stunden/Sekunden, „H:MM“ oder Programmende als Zeitstempel (z. B. Home Connect „Remaining program time“). Läuft das Gerät, zeigt Kraftwerk „noch … · fertig …“ vom Gerät statt der gelernten Dauer, auch in Live-Kachel und Startseite. Passende Sensoren werden zum Antippen vorgeschlagen.

## 2026.12.205 – 30. Dezember 2026

- Wartung: Die Wartung des 3D-Druckers aus Druckwerk (Druckplatte reinigen, Führungsstangen ölen, Düse prüfen, Lüfter reinigen, Riemen prüfen) steht jetzt auch unter Wartung – fällig nach Druckstunden, „bald“ mit geschätztem Termin aus den Druckstunden der letzten 30 Tage. „Erledigt“ unter Wartung setzt den Zähler in Druckwerk zurück. Keine doppelte Nachricht: gemeldet wird weiter von Druckwerk.
- Druckwerk (Tablet): Kamera und „Letzter Druck“ teilen sich eine Karte – beim Drucken die Kamera, sonst der letzte Druck; oben umschaltbar.
- Druckwerk (Tablet): Die Steckdose steht als Kachel bei Geschwindigkeit, Luftkanal und Druckraumlicht (An · Watt, antippen schaltet – nicht während eines Drucks) statt als eigene Karte hinter „+1 Steckdose“.

## 2026.12.204 – 30. Dezember 2026

- Therme (Tablet): Die Grafik nutzt jetzt die ganze Karte – Zeichnung über die volle Breite und Höhe, die drei Werte (Therme, Druck, Vorlauf) als Reihe darunter. Vorher blieb unter der Grafik viel Platz frei.
- Therme: eigene Farbskala für die Fußbodenheizung – unter 35 °C blau (kalt), 35–45 °C orange (normal), ab 45 °C rot (sehr warm). Heizkörper und Vorlauf behalten ihre Skala.

## 2026.12.203 – 30. Dezember 2026

- Tablet-Raster (Kraftwerk): Einige Sekunden nach dem Laden rutschten die Karten ein Stück nach unten aus dem Raster. Der Kraftwerk-Kopf wird live aktualisiert und bekam dabei seine Abstände zurück. Abstände der Raster-Seiten stehen jetzt fest im Stil, und ändert der Kopf seine Höhe, wird sofort neu eingepasst.

## 2026.12.202 – 29. Dezember 2026

- Tablet-Raster: Karten rutschten etwa 2 Sekunden nach dem Laden nach unten aus dem Raster. Ursache: Beim erneuten Einpassen (z. B. wenn Symbole nachladen) fehlten die hinter „+N weitere“ ausgeblendeten Karten in der Messung, und die Einblend-Animation verfälschte Höhen. Jetzt ergibt jedes erneute Einpassen exakt dasselbe Raster.

## 2026.12.201 – 29. Dezember 2026

- Tablet-Raster mit Größe „Groß“ bzw. „Kompakt“ (Einstellungen › Darstellung): Karten lagen versetzt zum Raster und ragten unten hinaus (z. B. Kraftwerk). Ursache: die Größe wirkt als Zoom, und Messungen und Raster rechneten in verschiedenen Maßstäben. Jetzt wird alles im selben Maßstab gerechnet; das Raster beginnt direkt unter der (gemessenen) Kopfkachel.
- Tablet-Raster: Jede Karte füllt genau ihre Rasterzeilen und wird nie höher; Kachelraster, die nicht ganz passen, zeigen ganze Kachelreihen und „Mehr“.

## 2026.12.200 – 29. Dezember 2026

- Tablet-Raster: Lädt nach dem Einpassen noch etwas nach (Symbole, Bilder, Schrift) und Karten werden dadurch höher, passt das Raster automatisch neu ein. Vorher konnten z. B. die Kraftwerk-Kacheln „Heute“ zu hoch werden und aus dem Raster rutschen.
- Tablet-Raster: Kachelreihen in Spalten werden nie höher als ihre Rasterzeilen.

## 2026.12.199 – 29. Dezember 2026

- Kraftwerk (Tablet): Die Kopfkachel saß tiefer als auf den anderen Seiten (leerer Streifen darüber) und zählte als Rasterzeile – behoben. Das Raster beginnt jetzt auch hier direkt unter dem Kopf.
- Kraftwerk (Tablet): Die Kacheln „Heute“ liegen in ganzen Rasterzeilen und werden nicht mehr von der Solar-Prognose überdeckt; der Energiefluss passt sich der Kartenhöhe an statt abgeschnitten zu werden.

## 2026.12.198 – 29. Dezember 2026

- Netzwerk: eigene Kopfkachel wie in Heizwerk – Geräte online, Internet, WLAN/LAN, Stand; Chips für „zu tun“, neue Geräte, NAS und Aktualisieren.
- Kopfkacheln aller Module sind immer gleich groß, egal wie viel drinsteht (Computer und Handy 161 px, Tablet 76 px). Text bleibt einzeilig, Chips stehen in einer Reihe und lassen sich seitlich wischen; Rollwerk-Szenen stehen mit in dieser Reihe.
- Tablet-Raster: Auf jeder Seite beginnt und endet das Raster an derselben Stelle – unter der Kopfkachel bis über der Fußzeile. Die Fußzeile ist immer da; die „Zu tun“-Zeile steht jetzt in der Fußzeile.
- Tablet-Raster: Kachel-Seiten (Lichtwerk, Rollwerk, Heizwerk › Räume und Lüften) liegen jetzt im Raster: Überschrift 1 Zeile, jede Kachelreihe ganze Zeilen. Passt nicht alles, gibt es Seite 2 – Wischen oder ‹ › in der Fußzeile.
- Tablet-Raster: Kacheln über den Spalten (z. B. Netzwerk) belegen ganze Rasterzeilen, die Spalten den Rest; „+N weitere“ belegt genau die letzte Zeile. „Raster anzeigen“ zeichnet eine Linienschar über die ganze Fläche.

## 2026.12.197 – 28. Dezember 2026

- Tablet: Kachel-Seiten – Lichtwerk, Rollwerk, Heizwerk › Räume und Lüften – nutzen wieder ihr eigenes Kachel-Raster. Vorher wurden Kachelreihen (z. B. „Außen“ in Lichtwerk mit zwei Lichtern) fälschlich als Spalten ins 12-Zeilen-Raster gelegt, und die Kopfkarte zählte als Rasterzeile.
- Tablet: Auf Seiten mit nur einer Spalte zählen Kopfkarte und Hinweiszeile nicht mehr zum Raster; die 12 Zeilen teilen sich die Fläche darunter.

## 2026.12.196 – 28. Dezember 2026

- Tablet: Neue Einstellung „Raster anzeigen“ (Einstellungen › Darstellung › Tabletmodus). Sie zeigt auf jeder Modulseite die 12 Zeilen je Spalte als Linien, die Spaltennummer mit belegten Zeilen und auf jeder Karte, welche Zeilen sie belegt („Z. 4–9 · 6 Zeilen“). Zum Ausblenden wieder ausschalten; gilt nur auf diesem Gerät.

## 2026.12.195 – 28. Dezember 2026

- Druckwerk (Tablet): Die Kacheln Geschwindigkeit, Luftkanal, Druckplatte und Druckraumlicht sind kompakter und belegen nur noch 3 statt 4 Rasterzeilen. Die frei gewordene Zeile bekommt die Kamera.

## 2026.12.194 – 28. Dezember 2026

- Startseite: Die Wartungskachel zeigt nur noch, was jetzt zu tun ist – fällige Aufgaben und offene Tickets („3 zu tun“). Was bald fällig wird, steht nur noch unter Wartung; ist nichts zu tun, zeigt die Kachel „erledigt“.

## 2026.12.193 – 28. Dezember 2026

- Druckwerk (Tablet): Die Druckerkarte passt jetzt in ihre 12 Rasterzeilen. Der Kopf ist kompakter, die Zeichnung nimmt die restliche Höhe ein und das AMS steht einzeilig darunter. Es braucht kein „Mehr“ mehr.

## 2026.12.192 – 28. Dezember 2026

**Tablet: alle Modulseiten im Raster mit 12 Zeilen**
- Nicht nur Wachwerk: Heizwerk (Räume, Lüften, Therme), Rollwerk, Lichtwerk, Kraftwerk, Beetwerk, Putzwerk, Druckwerk, Netzwerk und Wartung teilen die Fläche in 12 gleich hohe Zeilen je Spalte. Jede Karte belegt ganze Zeilen; die Kanten liegen über alle Spalten auf denselben Linien.
- Ruhige Karten 1 Zeile, kleine Karten bleiben ganz, Listen werden gekürzt („Mehr“), hintere Karten bei Platzmangel hinter „+N weitere“.
- Freie Zeilen gehen an Grafiken, Kamera, Karten und Listen. Karten ohne solchen Inhalt werden höchstens um 2 Zeilen gestreckt (keine leeren Riesenkarten); Kachel-Raster (Räume, Licht, Rollläden) werden nicht in die Länge gezogen.
- Startseite, Einstellungen, Protokoll, Berichte und Kalender wie bisher.

## 2026.12.191 – 28. Dezember 2026

**Tablet: Wachwerk im Raster 12 × 12**
- Wachwerk teilt die Fläche in 3 Spalten × 12 gleich hohe Zeilen. Jede Karte belegt ganze Zeilen, die Kanten liegen über alle Spalten auf denselben Linien.
- Ruhige Karten („Melder ok“, „Haus-Technik: alles läuft“, „Türen & Tore: alle zu“) belegen genau eine Zeile; kleine Karten wie die Alarmanlage bleiben ganz; lange Listen werden auf mindestens drei Zeilen gekürzt („Mehr“). Übriger Platz geht an Garten-Wache, Klingel bzw. die Liste „Heute“.
- Passt eine Spalte nicht, stehen die hinteren Karten hinter „+N weitere“ in der letzten Zeile.

## 2026.12.190 – 28. Dezember 2026

**Tablet: Raster für alle Modulseiten**
- Jede Modulseite (außer Start) füllt im Tabletmodus genau die Fläche zwischen Kopf- und Fußzeile: kein Scrollen mehr, nichts ragt über den Rand, die Spalten laufen bis zum unteren Rand.
- Die Karten einer Spalte teilen sich die Höhe: Grafiken (Therme, Drucker, Heizkurve, Karte) bzw. die letzte Karte nehmen freien Platz; kleine Karten bleiben ganz, lange Listen werden gekürzt und bekommen „Mehr“ – das öffnet die ganze Karte im Fenster. Passt eine Spalte auch gekürzt nicht, stehen die hinteren Karten hinter „+N weitere“.
- Einstellungen, Protokoll, Berichte und Kalender bleiben scrollbar.

## 2026.12.189 – 28. Dezember 2026

**Therme-Grafik: mehr Aussage**
- **Leitungsfarbe nach Temperatur:** Vorlauf, Rücklauf, Fußbodenheizung und Warmwasser färben sich nach dem gemessenen Wert (kühl blau → warm orange → heiß rot), auch die Heizkörper.
- **Temperaturen an den Leitungen:** kleine Schilder an Vorlauf, Rücklauf und an der Fußbodenheizung (Vorlauf → Rücklauf) – antippen öffnet den Verlauf. Links nur noch Therme, Druck und Vorlauf mit Spreizung.
- **Draußen:** Außentemperatur mit dem Vorlauf-Soll, das die Therme daraus macht; antippen öffnet die Heizkurve.
- **Warmwasser-Hahn** am Anschluss mit Ist/Soll; beim Zapfen tropft er.
- **Störung:** Anzeige der Therme rot mit Störcode (blinkt), Gehäuse rot umrandet; bei zu wenig Druck blinkt das Manometer orange.

## 2026.12.188 – 28. Dezember 2026

**Therme: Heizkörper und Fußbodenheizung in der Grafik**
- Rechts neben der Therme: Heizkörper und Fußbodenheizung mit Mischer, verbunden über Vorlauf (rot) und Rücklauf (blau). Beim Heizen läuft ein feiner Strich durch die Leitungen; die Heizkörper färben sich, wenn sie warm werden. An der Fußbodenheizung stehen Vorlauf → Rücklauf und die Spreizung.
- Heizkörper bzw. Fußbodenheizung antippen öffnet den Verlauf. Die Werte der Therme stehen links als Kacheln (Therme, Druck, Vorlauf, Rücklauf), Warmwasser darunter.
- Tablet: „Anlage jetzt“ bekommt mehr Breite.

## 2026.12.187 – 28. Dezember 2026

**Therme: Grafik im Hauswerk-Stil**
- „Anlage jetzt“ zeigt eine gezeichnete Wandtherme: Anzeige mit der Vorlauftemperatur, Brennerfenster mit Flamme (flackert beim Heizen, blau bei Warmwasser), Druckanzeige und die fünf Anschlüsse (Vorlauf, Warmwasser, Gas, Kaltwasser, Rücklauf) – Vorlauf und Rücklauf fließen sichtbar, wenn sie heizt.
- Werte an Linien: Therme (Zustand, Vorlauf-Soll), Vorlauf (Ist / Soll), Druck und Rücklauf mit Spreizung. Darunter Warmwasser und Fußbodenheizung. Jede Kachel öffnet wie bisher den Verlauf (Tag, Monat, Jahr).
- Wie beim Drucker: Computer und Tablet mit Linien, Handy mit Kacheln unter der Therme.

## 2026.12.186 – 28. Dezember 2026

**Putzwerk: Rausfahren ohne Wartezeit, wenn die Garage hängen bleibt**
- Meldet der Garagenmotor nur „öffnet“ und danach nichts mehr (Funkmeldung verloren), wartete Hauswerk bis zur Höchstzeit (z. B. 35 Sekunden), bevor der Roboter losfuhr. Jetzt lernt Hauswerk, wie lange die Garage zum Öffnen braucht (aus den Fahrten, bei denen sie „offen“ meldet), und fährt nach dieser Zeit plus 3 Sekunden los. Im Verlauf steht dann „Garage meldet weiter ‚öffnet‘“.

## 2026.12.185 – 28. Dezember 2026

**Druckwerk: Drucker-Ansicht im Hauswerk-Stil**
- Neue Ansicht unter Druckwerk › Drucker: ein gezeichneter Drucker mit AMS obendrauf. Die Spulen haben ihre echte Farbe, das aktive Fach ist hervorgehoben, der Druckraum leuchtet bei eingeschaltetem Licht, der Druckkopf fährt während des Drucks, das Objekt wächst mit dem Fortschritt und das Bett glüht, wenn es heiß ist.
- Werte an Linien: Düse, Druckraum, aktives Filament und Druckbett (Ist / Ziel). Oben der Auftrag mit Vorschaubild, Prozent, Balken, Schicht, Restzeit, Fertigzeit, Gewicht und Strom bisher.
- Darunter das AMS: je Fach eine Spule mit Farbe und Restmenge, Luftfeuchte und Temperatur. Daneben Kacheln für Geschwindigkeit, Luftkanal, Druckplatte und Druckraumlicht (zum Schalten).
- Tablet: Drucker links, Kacheln, Kamera und Steckdose rechts – ohne Scrollen; Druckstunden und Düse stehen dort unter Verlauf. Handy: Drucker oben, Werte als Kacheln darunter.

## 2026.12.184 – 27. Dezember 2026

**ⓘ wieder in Heizwerk**
- Heizwerk hat den ⓘ-Knopf „So funktioniert Heizwerk“ wieder in seiner Leiste (Räume · Lüften · Therme, auf dem Tablet in der Fußzeile) – mit Erklärungen zu Komfort/Eco, Fenster, Heizkurve, Befunden und Legionellenschutz. Die anderen Module bleiben ohne.

## 2026.12.183 – 27. Dezember 2026

**Navigationsleisten ohne ⓘ**
- Der ⓘ-Knopf („So funktioniert …“) ist aus allen Navigationsleisten entfernt – auf Computer, Handy und in der Fußzeile des Tablets. Module mit nur einem Reiter haben damit gar keine Leiste mehr.

## 2026.12.182 – 27. Dezember 2026

**Therme: weniger Text, mehr Überblick**
- **Nächster Schritt:** eine Karte mit genau einer Handlung – der wichtigste Befund (z. B. „Raumsoll an der Therme auf 22 °C stellen“), ein laufender Kurven-Test oder „Nichts zu tun“. „Warum?“ zeigt die Begründung. Ersetzt „Heizkurve begleiten“ auf der Seite (der Test startet von hier bzw. im Pop-up).
- **Befunde statt Abgleich:** je Punkt eine Zeile mit Ampel, Kurztitel und Zahl („Vorlauf-Grenze · 50 °C“, „Steilheit passt · 1,4“, „Küche fehlt Vorlauf · +5 K“). Antippen öffnet die Erklärung. „Benötigter Vorlauf je Raum“ ist eine Zeile darunter.
- **Wächter zeigt nur Auffälliges:** bei Ruhe eine Zeile „Alles unauffällig“; Legionellenschutz und Vorlauf-Entwicklung erscheinen nur, wenn etwas auffällt.
- Heizkurve überall in der kurzen Form, „Werte & Erklärung“ im Pop-up. Grundwissen (Heizkurve, Steilheit, Grenze, Legionellenschutz, Ampel) steht im ⓘ von Heizwerk.
- Tablet: Seite „Anlage“ mit Grafik, Wächter, Nächster Schritt; Seite „Heizkurve“ mit Diagramm und Befunden.

## 2026.12.181 – 27. Dezember 2026

**Warmwasser im Durchlauf (Kombitherme ohne Speicher)**
- Hauswerk erkennt selbst, wenn es keinen Speicher gibt: Der Warmwasser-Fühler fällt zwischen dem Zapfen unter 30 °C. Einstellbar unter Therme › Wächter › Einstellen: „Automatisch“, „Speicher“ oder „Durchlauf / Kombitherme“.
- Im Durchlauf gibt es keinen Legionellenschutz (nach DVGW W 551 keine Anforderung, es steht kein warmes Wasser) und keine Meldungen „Warmwasser wird nicht warm“ bzw. „erreicht den Sollwert nicht“ – die Zeile Legionellenschutz entfällt.

**Grenze des Vorlauf-Solls**
- Erreicht das Vorlauf-Soll der Therme an vielen Tagen genau denselben Höchstwert (z. B. immer 50 °C), zeigt die Heizkurve eine rote Linie „Grenze 50 °C“ und der Abgleich einen Hinweis: Die Grenze sitzt im Regler (max. Vorlauftemperatur des Heizkreises) bzw. an der Therme (Diagnosecode D.071); die Steilheit zu erhöhen hilft dann nicht.

**ⓘ auch in Lichtwerk, Rollwerk und Wachwerk**
- Module mit nur einem Reiter haben jetzt ebenfalls den ⓘ-Knopf „So funktioniert …“ – rechts neben der Zu-tun-Leiste, auf dem Tablet in der Fußzeile.

## 2026.12.180 – 27. Dezember 2026

**Kopfkacheln ohne „Einstellen“**
- Der Knopf „Einstellen“ ist aus allen Kopfkacheln entfernt (Therme, Lüften, Wartung, Wachwerk, Putzwerk, Beetwerk, Druckwerk). Die Einstellungen erreichst du weiter über Einstellungen; die Wartung hat unten auf der Seite „Wartung einstellen“.

**Tablet: Unterleiste in der Fußzeile**
- Die Reiter eines Moduls (z. B. Räume · Lüften · Therme, Räume · Roboter · Verlauf) stehen im Tabletmodus jetzt unten in der Fußzeile statt oben – oben bleibt mehr Platz für den Inhalt.
- Bei der Therme stehen daneben die Seitenknöpfe „Anlage“ und „Heizkurve“.

## 2026.12.179 – 27. Dezember 2026

**Tablet: Therme neu aufgeteilt**
- Seite „Anlage“: Anlagen-Grafik, Wächter und Heizkurve begleiten.
- Seite „Heizkurve“: Heizkurve, benötigter Vorlauf und Abgleich. Der benötigte Vorlauf ist zugeklappt und zeigt die Zahl der Abweichungen (Räume, denen Vorlauf fehlt) – Tippen klappt die Liste auf.
- Beim Wischen wird kein Text mehr markiert.

## 2026.12.178 – 27. Dezember 2026

**Tablet: Therme auf zwei Seiten**
- Seite 1 „Grafiken“: Anlage jetzt und Heizkurve – größer, nebeneinander.
- Seite 2 „Hinweise“: Wächter, Abgleich (alle Punkte, zweispaltig), benötigter Vorlauf und Heizkurve begleiten.
- Wechsel per Wischen oder über die Knöpfe „Grafiken“ / „Hinweise“ unter der Kopfzeile (die Zahl zeigt offene Wächter-Meldungen). Computer und Handy bleiben unverändert.

## 2026.12.177 – 27. Dezember 2026

**Therme: Hinweis, wenn die Integration gestört ist**
- Ist die Integration der Therme gestört (z. B. myVAILLANT vorübergehend gesperrt oder Anmeldung abgelaufen) bzw. sind alle Werte nicht verfügbar, steht oben „Keine Verbindung“ und in „Anlage jetzt“ ein Hinweis mit Grund – die angezeigten Werte sind dann evtl. veraltet.

**Tickets „Integration gestört“: Name jetzt auch bei bestehenden Tickets**
- Auch schon angelegte Tickets – auch solche „in Arbeit“, deren Problem nicht mehr gemeldet wird – zeigen jetzt den Namen der Integration statt der E-Mail-Adresse.

## 2026.12.176 – 27. Dezember 2026

**Gestörte Integrationen mit ihrem Namen**
- Tickets, Wartung, Haus-Technik und Briefing zeigen bei „Integration gestört“ jetzt den Namen der Integration (z. B. „myVAILLANT“) statt des Eintragstitels. E-Mail-Adressen als Titel werden nicht mehr angezeigt; ein sprechender Titel steht dahinter („Roborock · Robiboter“). Offene Tickets bekommen den neuen Titel beim nächsten Abgleich.

## 2026.12.175 – 27. Dezember 2026

**Legionellenschutz: nur noch Überwachung**
- Hauswerk schaltet beim Legionellenschutz nichts mehr – kein automatisches Aufheizen, kein „Jetzt aufheizen“, keine Änderung am Warmwasser-Soll oder an der Speicherladung. Es meldet nur, wenn der Speicher länger nicht 60 °C gehalten hat (wöchentlich bzw. täglich) oder über 12 Stunden unter 50 °C liegt.
- War „Automatisch aufheizen“ eingestellt, gilt jetzt „Überwachen“.
- Die Wächter-Zeile zeigt zusätzlich die aktuelle Speichertemperatur.

## 2026.12.174 – 27. Dezember 2026

**Putzwerk: Rausfahren hält wieder zuverlässig an**
- Der Roboter überhört „Pause“ manchmal, solange er noch abdockt bzw. gerade losrollt – dann fuhr er einfach weiter. Hauswerk prüft jetzt, ob er wirklich steht, und sendet „Pause“ bis zu dreimal (alle 3 Sekunden). Hilft auch das nicht, steht „hält nicht an“ im Protokoll.

## 2026.12.173 – 27. Dezember 2026

**Neu: Legionellenschutz nach DVGW W 551 / DIN 1988-200** (Heizwerk › Therme › Wächter)
- **Überwachen** (Standard): Hauswerk merkt sich, wann der Warmwasserspeicher zuletzt mindestens 60 °C für 30 Minuten gehalten hat. Liegt das länger als eine Woche (bzw. einen Tag) zurück, kommt die Meldung „Legionellenschutz überfällig“; liegt der Speicher über 12 Stunden unter 50 °C, warnt Hauswerk ebenfalls. Startwert aus der Statistik der letzten Tage.
- **Automatisch aufheizen** (selbst einschalten): Zum Termin (z. B. sonntags 13:00) hebt Hauswerk das Warmwasser-Soll an (Standard 65 °C), startet die Speicherladung, wartet bis der Speicher die Mindesttemperatur hält und stellt danach das alte Soll wieder her. Nach höchstens 3 Stunden wird abgebrochen und gemeldet. „Jetzt aufheizen“ startet von Hand.
- Zeile „Legionellenschutz“ in der Wächter-Karte: wann zuletzt 60 °C, nächster Termin bzw. Fortschritt beim Aufheizen.
- Hinweis auf Verbrühungsgefahr während der Aufheizung.

## 2026.12.172 – 26. Dezember 2026

### Heizkurve nach den Vaillant-Richtwerten
- **Beispielkurven** in der Heizkurve folgen jetzt den Richtwerten aus der myVaillant-App (gleiche gebogene Kurve, für 21 °C Raum): **älteres Haus** Heizkörper Steilheit 1,5 / mind. 30 °C, Fußboden 0,6 / mind. 20 °C; **gut gedämmt** Heizkörper 1,1 / mind. 25 °C, Fußboden 0,4 / mind. 15 °C. Umschalten unter Einstellungen › Therme & Heizkurve (ersetzt die Felder zur Auslegung).
- **Vaillant-Faustregel im Abgleich und im Vorschlag:** Fehlt den Heizkörper-Räumen nur bei mildem Wetter (ab 8 °C außen) Vorlauf, bei Frost aber nicht, schlägt Hauswerk vor, die **minimale Vorlauftemperatur** anzuheben (mit Zielwert) – nicht die Steilheit. Fehlt er bei Frost, bleibt es beim Vorschlag zur Steilheit.
- **Hinweis zur minimalen Vorlauftemperatur:** Liegt sie unter 25 °C und gibt es Räume mit Heizkörpern, nennt der Abgleich den Vaillant-Richtwert (25–30 °C, Fußboden 15–20 °C).

## 2026.12.171 – 26. Dezember 2026

### Heizkurve wie in der myVaillant-App
- Die Therme-Kurve rechnet jetzt mit der gebogenen Vaillant-Kurve statt einer Geraden: Vorlauf = Raumsoll + Steilheit × 2,3 × (Raumsoll − außen)^0,79 – angepasst an die Kurve der App (Steilheit 1,4, Raum 21 °C: 20° → 24, 10° → 42, 0° → 57, −10° → 69, −20° → 81 °C; Abweichung unter 1 K).
- Grafik bis 85 °C, damit die Kurve bei Frost nicht oben abgeschnitten ist; Tabelle (−10/0/10 °C) und der Hinweis „Raumsoll der Therme zu hoch“ rechnen mit derselben Kurve.
- Der Vorschlag zur Steilheit (aus „benötigt“) nutzt dieselbe Kurve: wie viel Kelvin mehr Vorlauf 0,1 Steilheit bei dieser Außentemperatur bringt.

## 2026.12.170 – 26. Dezember 2026

### Heizkurve: Linien statt Punktwolke
- Gemessene Werte (Heizkreis, FBH-Vorlauf, Vorlauf-Soll) erscheinen jetzt als **Mittel je Grad Außentemperatur** – Linie mit Punkten, dazu ein blasses Band für die übliche Spanne (10–90 %). Antippen/Zeigen eines Punkts nennt Mittel, Spanne und Anzahl Stunden.
- Gezählt werden nur Stunden, in denen die Therme heizen wollte (Soll ≥ 20 °C) – Pausen mit Vorlauf-Soll 0 ziehen die Linien nicht mehr nach unten (die Punkte am unteren Rand sind weg).
- „Benötigt“ (Räume bei ganz offenem Ventil) ebenfalls als Linie mit Dreiecken, Heizkörper und Fußboden getrennt.
- Handy: Das Fenster „Heizkurve“ (und andere breite Fenster) war seitlich abgeschnitten – passt jetzt in die Breite, die Tabelle scrollt für sich.

## 2026.12.169 – 26. Dezember 2026

### Wachwerk: aufgeklappte Karten wieder zuklappen
- Türen & Tore, Melder und Haus-Technik ließen sich aus der ruhigen Zeile aufklappen, aber nicht wieder zuklappen. Jetzt sitzt rechts im Kopf der aufgeklappten Karte ein Pfeil nach oben (Handy, Tablet, Computer).

## 2026.12.168 – 26. Dezember 2026

### Wachwerk am Handy: feste Reihenfolge
- Alarmanlage · Wetter & Draußen (bei Unwetter direkt darunter „Draußen sichern“) · Garten-Wache · Klingel – danach Türen & Tore, Melder, Haus-Technik und Sicherheits-Check (Auffälliges zuerst) und Heute. Computer und Tablet unverändert.

## 2026.12.167 – 26. Dezember 2026

### Unterleiste mit nur einem Reiter entfällt
- Seit die Berichte einen eigenen Bereich haben, hatten Lichtwerk („Licht“) und Rollwerk („Rollläden“) nur noch einen Reiter – die Leiste ist dort jetzt weg (Computer, Tablet, Handy). Module mit mehreren Seiten behalten ihre Leiste.

## 2026.12.166 – 26. Dezember 2026

### Wand-Tablet: Wachwerk, Druckwerk und Netzwerk mit echten Inhalten nachgebessert
- **Wachwerk:** Spalte 2 wieder Wetter & Draußen und Klingel, Spalte 3 Garten-Wache (Kamerabild) und Heute – die Haus-Technik bleibt eingeklappt, solange nichts auffällig ist.
- **Druckwerk › Drucker:** drei Spalten – Druck · Kamera · Temperaturen, Steckdose, Drucker (die Kamera war unten abgeschnitten).
- **Netzwerk › Übersicht:** Mesh am Tablet als kompakte Liste unter dem NAS (zwei Spalten), die Karte mit Linien über „Karte“.
- Vorschau-Testdaten um Druckerkamera und Titelbild ergänzt, damit Prüfungen näher an den echten Seiten sind.

### Haus-Technik: schlafender NAS ist nicht „auffällig“
- Ein NAS, der aus ist, sich aber per Wake-on-LAN wecken lässt, steht in der Karte Haus-Technik jetzt grau als „schläft · weckbar über Netzwerk › Server“ und zählt nicht mehr als „1 auffällig“ (die Karte bleibt am Tablet eingeklappt mit „alles läuft“).
- Ein NAS, der wirklich nicht erreichbar ist (nicht weckbar), steht rot als „offline“ und zählt weiter.

## 2026.12.165 – 26. Dezember 2026

### Wand-Tablet (1280 × 800): alle Ansichten durchgesehen und angepasst
- **Protokoll:** war am Tablet verrutscht (Liste halb außerhalb) – jetzt links Kopf, Filter und Suche (bleibt stehen), rechts die Liste.
- **Heizwerk › Therme:** drei Spalten – Anlage & Wächter · Abgleich & benötigter Vorlauf · Heizkurve & Probelauf; Grafik größer, lange Erklärtexte am Tablet ausgeblendet.
- **Wachwerk › Sicherheit:** Spalte 2 Draußen sichern & Klingel, Spalte 3 Garten-Wache, Wetter & Draußen und Heute (Spalte 1 unverändert).
- **Netzwerk › Übersicht:** drei Spalten – Zu tun & Bildschirmzeit · Funk & Mesh · NAS.
- **Wartung:** drei Spalten – Tickets & Gerätezustand · Fällig · Updates, Demnächst, Später, Kosten; je Liste höchstens 4 Einträge, Rest über „alle zeigen“.
- **Einstellungen:** drei Spalten statt zwei.
- **Rollwerk:** ab 4 Rollläden 4 Kacheln je Reihe.
- **Druckwerk › Filament:** Erklärtext zu den Spulen hinter ⓘ, „Spule ins Lager“ wieder sichtbar.
- Therme, Wachwerk und Protokoll scrollen, falls mit echten Daten doch mehr da ist, statt abzuschneiden.

## 2026.12.164 – 26. Dezember 2026

### Berichte: Putzwerk und Druckwerk wieder in den Modulen, ohne Kopfzeile, am Tablet sofort sichtbar
- Die Verläufe von Putzwerk und Druckwerk stehen wieder als Reiter „Verlauf“ im jeweiligen Modul; Berichte zeigt Heizwerk · Lichtwerk · Kraftwerk.
- Druckwerk: Wartung wieder unter „Verlauf“ (wie vor 2026.12.162).
- **Ohne Kopfzeile:** Die Karte „n Hinweise / Alles gut“ oben in den Berichten entfällt. Hinweise stehen weiter gelb an der Karte und als Zahl am Reiter (jetzt auch am ersten Reiter).
- **Tablet: Berichte sofort sichtbar** – die Karten stehen mit Inhalt (Diagramme, Listen) in zwei Spalten, ohne Antippen und ohne Pop-up; Zuklappen gibt es am Tablet nicht mehr.

## 2026.12.163 – 26. Dezember 2026

### Morgen-Briefing Stufe 2: Abend-Rückblick und „Nur wenn es etwas gibt“
- **Abend-Rückblick** (eigene Uhrzeit, Standard 21:00, bis 2 Std. nachholen): der Tag im Haus und der Blick auf morgen – höchstens 8 Zeilen, Offenes zuerst. Bausteine:
  - 🚪 **Noch offen:** Fenster (Heizwerk), Türen und Tore (Wachwerk)
  - 📅 **Morgen:** Müllabfuhr („heute Abend rausstellen“), Termine und Geburtstage, Wetter mit Frost („Auto abdecken, Glätte“) und Sturm („Gartenmöbel sichern“)
  - ⚡ **Strom heute:** Sonne, Netz, Einspeisung, Kosten (Preis aus dem Energie-Dashboard), Anteil selbst erzeugt
  - 🔥 **Heizung heute:** Heizstunden, Fenster geöffnet, Räume mit langer Fensterpause
  - ✅ **Erledigt heute:** gesaugt (Räume), gemäht, gedruckt, Geräte fertig (noch ausräumen)
- **„Nur wenn es etwas gibt“** – getrennt für morgens und abends: Sind nur Info-Zeilen dabei (keine Warnung, nichts zu tun), wird nichts gesendet; steht im Protokoll und unter „Zuletzt“.
- Fenster unter Einstellungen › Alltag › **Briefing morgens & abends** mit den Reitern Morgens/Abends, je eigene Bausteine, Vorschau und „Probe senden“. Gleiche Empfänger, im Urlaub beide pausiert.

## 2026.12.162 – 26. Dezember 2026

### Garagentore: zuverlässiger bei trägem Antrieb
- Auf/Stopp/Zu an den Garagentor-Kacheln (Rollwerk) und „Schließen“ in Wachwerk laufen jetzt über Hauswerk statt direkt an Home Assistant.
- **Umschalten während der Fahrt** (z. B. öffnet → Zu): erst Stopp, 1,5 Sek. warten, dann die Gegenrichtung – viele Antriebe (z. B. Aqara) schlucken das direkte Umschalten.
- **Geschluckter Befehl wird wiederholt:** meldet das Tor 6 Sek. lang keine Bewegung, sendet Hauswerk den Befehl einmal erneut (Protokoll: „Befehl wiederholt“); reagiert es auch dann nicht: „… reagiert nicht“ im Protokoll.
- **Mehrfach tippen:** der letzte Befehl gilt, ältere werden verworfen.
- Meldet das Tor schon das Ziel (Aqara meldet „zu“ teils falsch), wird einmal gesendet, ohne Wiederholung.

### Berichte: auch Putzwerk und Druckwerk
- Die Verläufe von Putzwerk (Woche, Fahrten) und Druckwerk (Druckbuch) stehen jetzt unter **Berichte**; die Reiter „Verlauf“ in den Modulen entfallen, alte Adressen funktionieren weiter.
- Druckwerk: Die Wartung (Düse, Druckplatte …) steht jetzt auf der Seite „Drucker“, der Hinweis „Wartung“ am Reiter „Drucker“.

## 2026.12.161 – 26. Dezember 2026

### Neuer Bereich „Berichte“
- Die Berichte sind aus den Modulen herausgelöst und haben einen eigenen Bereich – wie Tagesablauf, Termine und Wartung. Oben wechselt man zwischen **Heizwerk · Lichtwerk · Kraftwerk**; der zuletzt geöffnete Bericht kommt beim nächsten Mal wieder.
- Erreichbar über die Leiste links am Tablet (über Einstellungen), die Modulleiste am Computer, „Mehr“ am Handy und die Suche.
- In Heizwerk, Lichtwerk und Kraftwerk entfällt der Reiter „Bericht“; Links wie „Bericht“ in den Karten führen weiter dorthin.
- Neue Adressen `/hauswerk/berichte/heizwerk`, `…/lichtwerk`, `…/kraftwerk`; die alten (`/hauswerk/heizen/bericht` …) funktionieren weiter.

## 2026.12.160 – 25. Dezember 2026

### Wand-Tablet: abgestimmt auf das Galaxy Tab A8 (1280 × 800)
Alle Seiten im Tabletmodus bei 1280 × 800 (Tab A8, 1920 × 1200 bei 1,5-facher Skalierung) durchgesehen:
- **Druckwerk › Filament:** zweispaltig – links AMS, rechts Bald leer, Spulen und Lager; vorher eine Spalte, die unten abgeschnitten war.
- **Heizwerk › Therme:** links zuerst die Anlagengrafik, darunter der Wächter – die Grafik ist ohne Scrollen ganz zu sehen.
- **Netzwerk:** Kacheln (Internet, Geräte, Mesh, NAS) und NAS-Schächte nehmen die Kartenfarbe des Themes statt Weiß als Rückfall.

## 2026.12.159 – 25. Dezember 2026

### Wachwerk › Wand-Tablet: Spalten neu
- Spalte 1: Alarmanlage, Türen & Tore, Melder, darunter Haus-Technik und Sicherheits-Check.
- Spalte 2: Wetter & Draußen, Klingel.
- Spalte 3: Garten-Wache (mit Kamerabild) und Heute.

## 2026.12.158 – 25. Dezember 2026

### Heizwerk › Therme: Verlauf mit Raster
- Die Diagramme im Verlauf-Fenster haben jetzt ein Raster mit Beschriftung: Temperaturen in 10-Grad-Schritten (z. B. 30°, 40°, 50°, 60°), Spreizung in 2 K, Wasserdruck in 0,5 bar, Gas und Brennerstarts in runden Schritten.

## 2026.12.157 – 25. Dezember 2026

### Heizwerk › Therme: Werte antippen – Verlauf für Tag, Monat und Jahr
- In der Thermengrafik lassen sich alle Werte antippen: Vorlauf, Rücklauf, Fußbodenheizung (Vorlauf/Rücklauf/Spreizung), Wasserdruck, Warmwasser und die Therme selbst (Brenner). Mit ‹ › geht es zum nächsten Wert, dazu Gas fürs Heizen und die Außentemperatur.
- **Tag:** Linie über 24 Std., Soll gestrichelt, Heizphasen des Brenners hinterlegt.
- **Monat:** je Tag Spanne Min–Max und Mittel; beim Vorlauf zusätzlich wetterbereinigt „Vorlauf bei 0 °C außen“.
- **Jahr:** je Monat Spanne und Mittel, das Vorjahr als graue Linie.
- Zurückblättern zu gestern, Vormonat, Vorjahr; unten Min · ⌀ · Max (Gas: Summe, je Tag, Vorjahr; Brenner: Starts, Laufzeit, Minuten je Start).
- Wasserdruck mit den Grenzen des Wächters als Linien. Daten aus der Langzeitstatistik von Home Assistant; der Brenner-Verlauf reicht so weit, wie der Recorder Zustände aufhebt.

## 2026.12.156 – 25. Dezember 2026

### Heizwerk › Therme: Vorlauf im Blick
- **Vorlauf-Entwicklung:** Hauswerk vergleicht täglich den Vorlauf der letzten 7 Tage mit den 3 Wochen davor – bereinigt um das Wetter (Vorlauf je Außentemperatur). Steigt oder sinkt er bei gleichem Wetter um mehr als 4 K (einstellbar), kommt eine Meldung. In der Wächter-Karte steht immer der aktuelle Stand: Abweichung, Vorlauf bei 0 °C außen jetzt und vorher.
- **Vorlauf erreicht das Soll nicht:** heizt die Therme über 1 Std. und der Heizkreis-Fühler bleibt mehr als 10 K unter dem Vorlauf-Soll, meldet Hauswerk das.

## 2026.12.155 – 25. Dezember 2026

### Heizwerk › Therme: Thermen-Wächter
Hauswerk leitet aus den Werten der Therme eigene Fehlermeldungen ab – neue Karte „Wächter“ in Heizwerk › Therme, zwei Nachrichtenarten „Therme“ (normal) und „Therme – dringend“ (auch in der Ruhezeit).
- **Wasserdruck:** Warnung unter 1,2 bar, dringend unter 1,0 bar, zu hoch über 2,5 bar; dazu schleichender Druckverlust über die letzten Tage (Hinweis auf Leck oder Ausdehnungsgefäß).
- **Störung & Verbindung:** Fehlercode der Therme (mit Code und Text), Therme länger als 30 Min. offline.
- **Warmwasser:** Speicher bleibt 2 Std. weit unter Soll; Speicher erreicht den Sollwert eine Woche lang nie.
- **Fußbodenheizung:** Vorlauf zu heiß (Grenze einstellbar, dringend), Spreizung dauerhaft sehr klein oder sehr groß, Vorlauf bleibt beim Heizen kalt.
- **Takten:** zu viele Brennerstarts je Stunde.
- **Gas je Heizgradtag:** Verbrauch +30 % gegenüber der Vorwoche bei gleichem Wetter.
- **Heizkurve:** Vorschlag aus der Kurven-Auswertung (steiler/flacher) als Hinweis.
- **Ventile der Fußbodenheizung (Homematic):** Fehlerposition, Stellbereich zu klein/groß, schwergängig – gebündelt in einer Meldung; Feuchtigkeitsalarm dringend.
- Grenzen unter Therme › Wächter › Einstellen; abschaltbar.

## 2026.12.154 – 25. Dezember 2026

- Lichtwerk: Ausgeschaltete Leuchten zeigen auf der Kachel kein großes „aus“ mehr – nur Name und Profil. Eingeschaltete zeigen wie bisher die Helligkeit (bzw. „an“), nicht erreichbare „–“.

## 2026.12.153 – 25. Dezember 2026

- Lichtwerk: **Lichtrollen** (nach dem Vorbild von Magic Areas).
  - Jede Leuchte hat eine Rolle: Decke, Arbeitslicht, Akzent oder Nachtlicht. Standard „Auto“ errät sie aus dem Namen (z. B. „Decke …“, „LED …“, „Stehlampe“, „Nachtlicht …“) und zeigt den Vorschlag; ändern unter Leuchte › Aussehen.
  - **Profile schalten nur bestimmte Rollen:** unter „Licht“ „Für Leuchten mit Rolle“ – z. B. Fernsehlicht nur Akzente, die Decke bleibt aus. Die Vorlage „Fernsehlicht“ ist jetzt so voreingestellt. Leuchten ohne Rolle schaltet das Profil wie bisher.
  - **Nachts nur Nachtlicht:** unter „Nachtlicht“ „Nachts nur Leuchten mit Rolle“ – bei Bewegung in der Nacht geht dann z. B. nur das Orientierungslicht an.
  - **Raum-Knöpfe:** In der Raumansicht gibt es je Rolle einen Knopf (Decke, Akzent, …), der alle Leuchten dieser Rolle im Raum an- bzw. ausschaltet.

## 2026.12.152 – 25. Dezember 2026

- Lichtwerk:
  - **Wecklicht:** neuer Abschnitt im Profil und Vorlage „Wecklicht“. Vor der Weckzeit (Standard 20 Min.) wird das Licht in kleinen Schritten heller und kühler – von 2000 K fast dunkel bis zum Ziel (Standard 100 %, 4000 K), mit 60 s Übergang wie ein Sonnenaufgang. Danach bleibt es eine Weile an (Standard 30 Min.) und geht aus. Weckzeit fest oder vom Handy-Wecker (Companion-App „Nächster Wecker“); Tage wie unter „Tage“ (z. B. nur Arbeitstage).
  - **Werte nachsetzen:** Kommt eine Leuchte wieder (z. B. Strom am Lichtschalter zurück) und soll an sein, setzt Lichtwerk Helligkeit und Farbe sofort neu. Geht sie an, obwohl Lichtwerk aus wollte, gilt das als „am Schalter eingeschaltet“ – die Automatik wartet. 30 s nach jedem Befehl prüft Lichtwerk auch Helligkeit und Weißton; weichen sie deutlich ab, wird bis zu 2× nachgesetzt („Wert nachgesetzt“ im Protokoll).
  - **Tageskurve:** Im Profil-Fenster zeigt eine Kurve den heutigen Tag – Fläche, wenn das Licht laut Plan an ist (Höhe = Helligkeit, Farbe = Weißton bzw. Farbe), gestrichelt die Helligkeit bei Bewegung bzw. von Hand, ein Strich für jetzt. Sie aktualisiert sich bei jeder Änderung, schon vor dem Speichern.

## 2026.12.151 – 25. Dezember 2026

- Lichtwerk:
  - **Von Hand gedimmt (wie Adaptive Lighting):** Dimmt jemand eine Leuchte selbst oder ändert Weißton oder Farbe – per Schalter, in der Hersteller-App oder in Home Assistant –, regelt Lichtwerk diese Leuchte nicht mehr nach (kein dynamisches Nachführen, keine Szenen-Wechsel) bis zum nächsten Wechsel bzw. der eingestellten Zeit. Das Nachzeichnen des eigenen Befehls (Überblenden, Gerät meldet den Zielwert) zählt nicht. Im Protokoll steht z. B. „von Hand gedimmt auf 30 %“ oder „Weißton 4000 K“.
  - **Kachel leuchtet in der Farbe der Leuchte:** Eine eingeschaltete Leuchte färbt ihre Kachel in ihrer Farbe bzw. ihrem Weißton, kräftiger je heller sie ist.
  - **Wischen dimmt:** Nach rechts bzw. links über eine dimmbare Licht-Kachel wischen ändert die Helligkeit – Balken und Wert laufen mit, ganz nach links schaltet aus. Tippen öffnet wie bisher das Fenster mit Farbe und Weißton, senkrecht wird weiter gescrollt.

## 2026.12.150 – 25. Dezember 2026

- Heizwerk › Raum bearbeiten: Die **Raumart** steht jetzt im ersten Reiter „Raum“ (vorher versteckt unter Fenster & Lüften). Standard bleibt „Aus dem Namen“ – dabei steht, was erkannt wurde (z. B. „Aus dem Namen: Bad“); ändern lässt sie sich jederzeit.

## 2026.12.149 – 25. Dezember 2026

- Heizwerk › Raum bearbeiten: Man sieht jetzt klar, ob etwas zu tun ist.
  - **Punkte an den Reitern** nur noch, wenn dort etwas zu tun ist: rot = Störung (Thermostat, Raumfühler, Feuchtesensor, Fensterkontakt oder CO₂-Sensor nicht erreichbar, Notbetrieb), orange = Empfehlung. Angepasste Werte bekommen keinen Punkt mehr.
  - **Empfehlungen nur mit Anlass:** Feuchtesensor in Bad, Schlafzimmer und Küche; „Ausgleich“, wenn das Thermostat 2 °C oder mehr neben dem Raumfühler misst. Pflicht ist nur ein Thermostat – ohne ist der Raum ein Messraum. CO₂, Präsenz und Sonne werden nie angemahnt.
  - **„Gibt es hier nicht“ bzw. „Passt so“** blendet eine Empfehlung in diesem Raum dauerhaft aus (wird sofort gespeichert).
  - **Zeile oben im Dialog:** „Alles eingerichtet“ oder was zu tun ist – antippen springt zum Reiter.
  - **Angepasste Werte** stehen am Feld: „angepasst · Standard“ setzt mit einem Tipp auf den Wert der Heizungsart zurück.
  - **Raumkachel:** roter bzw. oranger Punkt neben dem Namen, wenn im Raum etwas zu tun ist.

## 2026.12.148 – 25. Dezember 2026

- Heizwerk › Lüften: Nachtlüften nach dem Vorbild von „Raumklima“ verfeinert.
  - **Kältewarnung:** Schläft jemand bei offenem Fenster und fällt der Raum unter 12 °C, kommt einmal je Nacht „Fenster offen – sehr kalt“, auch in der Ruhezeit. Grenze einstellbar (0 = aus), eigene Nachrichtenart „Nachts offen – sehr kalt“.
  - **Morgen-Erinnerung wiederholt:** Ist das Fenster nach der Nacht noch offen, kommt „Fenster schließen – die Heizung wartet“ alle 30 Minuten, höchstens 6×. „Gesehen“ oder „Später“ beendet bzw. verschiebt sie.
  - **Nur wenn jemand da ist:** Ist niemand zu Hause, gilt ein offenes Fenster nicht als Nachtlüften, sondern als normales Lüften mit Erinnerung.
  - **Wochenende und Feiertage:** Die Nacht endet dann später (Standard 9:00, einstellbar).
  - **Schlafzeiten lernen:** Aus den Nächten bei offenem Fenster lernt Heizwerk Bett- und Aufstehzeit, Werktag und Wochenende getrennt, ab 4 Nächten (letzte 6 Wochen). Das Nachtfenster reicht dann von 30 Min. davor bis 30 Min. danach, nie kürzer als eingestellt. Die gelernten Zeiten stehen in den Lüften-Einstellungen.

## 2026.12.147 – 24. Dezember 2026

- Bildschirmschoner und Abzeichen: Wartung erschien doppelt – einmal für Wartungsaufgaben, einmal für Meldungen von Hauswerk selbst (Geräte, Tickets, Dienste), beide mit demselben Symbol. Jetzt ist es ein Symbol mit einer gemeinsamen Zahl.

## 2026.12.146 – 24. Dezember 2026

- Tablet: Auf den Bereichs-Kacheln überlagern sich keine Anzeigen mehr. Der Akku der Kraftwerk-Kachel saß über dem Ende der Verlaufslinie, die Zeile „Bezug …“ lief unter das Modul-Logo. Akku, Einspeisung, Trommel, Drucker, Klingel und Mülltonne stehen jetzt oben links neben dem Logo; die Zeile unter dem Wert hält Abstand zum Logo.

## 2026.12.145 – 24. Dezember 2026

- Netzwerk: Ein Server, der sich per Wake-on-LAN wecken lässt (z. B. MazorNAS), gilt als „schläft“, wenn er aus ist. Dann gibt es keine Nachricht „nicht erreichbar“, keine Offline-Meldung seines Netzwerkgeräts und keinen Eintrag in „Zu tun“. In Netzwerk steht grau „schläft“ mit dem Knopf „Aufwecken“. Server ohne Wake-on-LAN werden wie bisher nach 10 Minuten gemeldet.

## 2026.12.144 – 24. Dezember 2026

- Behoben – Putzwerk „Rausfahren“: Das Tor ging auf, der Roboter blieb aber in der Station.
  - Der Roboter meldet „saugt“ schon beim Abdocken, also bevor er rollt. Hauswerk hat ihn deshalb zu früh angehalten. Jetzt wartet es, bis er vom Ladegerät weg ist, und lässt ihn erst danach die eingestellte Zeit fahren. Angehalten wird nur, wenn er dann noch fährt.
  - Der Garagenmotor (Aqara-Vorhangmotor) meldet nach dem Öffnen fälschlich „schließt“ bzw. „zu“, die Stellung bleibt bei 0 %. Hauswerk hat deshalb bis zum Zeitlimit auf „offen“ gewartet. Jetzt gilt das Tor als offen, sobald der Motor nach dem Öffnen stehen bleibt; einmalig steht ein Hinweis im Protokoll.
  - „Schließen“ von Hand wird jetzt immer gesendet, auch wenn der Motor schon „zu“ meldet.

## 2026.12.143 – 24. Dezember 2026

- Behoben: Die Flamme an heizenden Räumen rutschte seit 2026.12.132 in Heizwerk und auf der Startseite als abgeschnittener Kreis in die untere rechte Ecke der Kachel. Sie steht wieder oben neben dem Raumsymbol und flackert dort.

## 2026.12.142 – 24. Dezember 2026

- Startseite: In der Kopfzeile steht rechts oben ein großes, fast durchsichtiges Symbol – Sonne am Tag, Mond in der Nacht, bei Wolken, Regen, Schnee, Nebel oder Gewitter das passende Wettersymbol. Ohne Bewegung, Schrift und Knöpfe bleiben gut lesbar.

## 2026.12.141 – 24. Dezember 2026

- Startseite: Die Kopfzeile mit Uhr und Begrüßung ist wieder wie früher – ohne Himmel nach Tageszeit, Sonne und Sterne. Die Knöpfe darin sind damit wieder gut lesbar. Die Geburtstagszeile bleibt.

## 2026.12.140 – 23. Dezember 2026

- Putzwerk: Der Saugroboter erscheint als Bild, wie der Mäher in Beetwerk. Beim Saugen drehen sich Seitenbürste und Rad und Staub fliegt. In der Station steht er vor der Ladestation und lädt (Blitz). Bei einem Fehler blinkt er rot, bei Pause leuchtet die LED orange. Mit Mopp ist das Wischpad zu sehen.
- Putzwerk: Die Garage des Saugroboters wird als Tor-Bild wie die Garagentore in Rollwerk gezeigt. Beim Öffnen und Schließen bewegt sich das Tor; zu ist sie grün, offen orange.

## 2026.12.139 – 23. Dezember 2026

- Startseite: Im Himmel hinter der Uhr fallen kein Regen und Schnee mehr, auch Wolken und Nebel sind weg – das Wetter zeigt die Wetterkachel. Die Himmelsfarbe nach Tageszeit sowie Sonne und Sterne bei klarem Himmel bleiben.

## 2026.12.138 – 23. Dezember 2026

- Geburtstagszeile wieder da: Hat jemand laut Kalender heute Geburtstag, steht groß „🎂 Heute: Name (Alter)“ oben auf der Startseite, einmal am Tag je Gerät mit Konfetti. Advent-Schnee und Ostereier bleiben weg.

## 2026.12.137 – 23. Dezember 2026

- Anlässe im Kopf der Startseite wieder entfernt (Advent-Schnee, Ostereier, Geburtstagszeile mit Konfetti). Belohnung beim Erledigen und farbiger Streifen bei „Zu tun“ bleiben.

## 2026.12.136 – 23. Dezember 2026

- **Belohnung beim Erledigen:** „Erledigt“ in „Zu tun“ wird grün mit Haken, die Zeile wischt zur Seite. War es der letzte Punkt, erscheint kurz „Alles erledigt ✨“ mit Konfetti.
- **Anlässe im Kopf der Startseite:**
  - Vom 1. bis 26. Dezember fällt leiser Schnee (wenn es nicht ohnehin regnet oder schneit).
  - Von Karfreitag bis Ostermontag wackeln vier bunte Ostereier.
  - Hat jemand laut Kalender heute Geburtstag, steht groß „🎂 Heute: Name (Alter)“ oben. Einmal am Tag je Gerät gibt es Konfetti dazu.
- **Farbiger Streifen bei „Zu tun“:** Jede Zeile hat links einen schmalen Streifen in der Farbe ihres Moduls, z. B. Orange für Heizwerk oder Grün für Wartung.
- Bei „Bewegung reduzieren“ bleibt alles still.

## 2026.12.135 – 23. Dezember 2026

- Startseite: Die Modulfarbe der Bereichs-Kacheln ist deutlich zurückhaltender (etwa halb so kräftig, im hellen und dunklen Design).

## 2026.12.134 – 23. Dezember 2026

- Behoben: Amtliche Warnungen mit langem Text (z. B. Rauchentwicklung durch Brand) ließen sich nicht quittieren. Statt „Erledigt“ kam die Meldung „length of value must be at most 200 at 'key'“. Lange Hinweise bekommen jetzt einen gekürzten, eindeutigen Schlüssel.
- Warntexte der Städte und Gemeinden (NINA) werden bereinigt: `<br/>`, wörtliche `\n` und HTML-Zeichen wie `&amp;` erscheinen nicht mehr im Text, sondern werden zu Zeilenumbrüchen bzw. Zeichen.

## 2026.12.133 – 23. Dezember 2026

- Noch mehr Bewegung, wenn etwas passiert (alles still bei „Bewegung reduzieren“):
  - **Rollläden und Tore:** Die Lamellen eines fahrenden Rollladens laufen in Fahrtrichtung, das Fenster leuchtet blau. Das Garagentor-Bild hebt bzw. senkt sich, solange das Tor fährt.
  - **Heizwerk:** Bei Boost steigen Wärmewellen aus der Raumkachel. Beim Lüften zählt ein blauer Ring die Lüftdauer, dazu wehen Windlinien. Ist ein Fenster bei Frost (unter 5 °C) offen, wachsen Eiskristalle von den Ecken herein.
  - **Kraftwerk:** Der Akku auf der Kachel füllt sich beim Laden und leert sich beim Entladen. Bei Einspeisung pulsieren Punkte zum Strommast. Trockner taumelt, Spülmaschine spritzt, Waschmaschine dreht sich. Meldet der Wächter ein Gerät wie den Kühlschrank, dreht sich eine Schneeflocke.
  - **Lichtwerk:** Eine eingeschaltete Lampe glimmt in ihrer Farbe und so hell wie eingestellt. Bei Licht über Bewegungsmelder schrumpft ein Ring bis „aus“.
  - **Beetwerk und Druckwerk:** Ein Sprinkler sprüht, solange bewässert wird. Beim Drucken wächst ein Teil Schicht für Schicht in der Farbe der aktiven Spule; trocknet das AMS, steigen Hitzewellen.
  - **Wachwerk und Termine:** Die Glocke wackelt 5 Minuten nach dem Klingeln. Ist die Alarmanlage scharf, pulsiert das Schild; bei Rauch oder Wasser pulsiert die Kachel rot. Die Mülltonne wackelt, wenn heute Abfuhr ist.
  - **Glocke und Zu tun:** Kommt eine neue Nachricht, schwingt die Glocke oben zweimal. Eine neue Zeile in „Zu tun“ rutscht sanft herein.

## 2026.12.132 – 23. Dezember 2026

- Startseite lebhafter:
  - **Himmel hinter Uhr und Begrüßung:** Die Farbe folgt dem Sonnenstand – morgens rosa, tagsüber blau, abends violett-orange, nachts dunkelblau mit funkelnden Sternen. Das Wetter kommt dazu: Sonne, ziehende Wolken, Regen- oder Schneefall, Nebel. Die Schrift wird nachts hell.
  - **Modulkacheln in ihrer Farbe:** jede Kachel mit einem zarten Verlauf in der Farbe ihres Moduls, die große Zahl in Modulfarbe – hell und dunkel.
  - **Bewegung, wenn etwas läuft:** Die Flamme an heizenden Räumen flackert (Startseite und Heizwerk). Fließt Solarstrom, wandern Lichtpunkte über die Kraftwerk-Kachel; läuft eine Waschmaschine, dreht sich ihr Symbol. Der Mäher fährt über die Beetwerk-Kachel, solange er mäht, ebenso der Saugroboter über die Putzwerk-Kachel. Ist am Gerät „Bewegung reduzieren“ eingestellt, bleibt alles still.

## 2026.12.131 – 23. Dezember 2026

- Druckwerk › Filament: **Verbrauch je Spule und Spulen-Lager.**
  - **Spulen:** Jede Bambu-Spule wird an ihrem RFID-Chip erkannt und einmal angelegt; das Protokoll meldet „Neue Spule …“. Zu jeder Spule zeigt Druckwerk den Rest in Gramm, das bisher verbrauchte Filament und die Zahl der Drucke. Wurde eine Spule aus dem AMS genommen, steht sie als „nicht im AMS“ weiter in der Liste.
  - **Verbrauch je Druck:** Das Gewicht jedes Drucks geht an die benutzte Spule. Bei mehreren Farben wird es nach dem Rückgang des Rests aufgeteilt, ohne messbaren Rückgang zu gleichen Teilen; ein abgebrochener Druck zählt anteilig. Im Druckbuch steht dazu je Druck ein Farbpunkt mit Gramm.
  - **Lager:** Originalverpackte Spulen mit Anzahl (+/−) eintragen. „Spule ins Lager“ bietet die bekannten Spulen als Vorlage an.
  - **Bald leer:** Spulen im AMS mit höchstens 20 % Rest, jeweils mit „2× im Lager“ (gleicher Name und Farbe) oder „nachkaufen“.
  - **Zeitraffer:** Hat der Drucker beim Druck einen Zeitraffer aufgenommen, steht „Zeitraffer“ im Druckbuch. Das Video selbst liegt auf dem Drucker bzw. in Bambu Handy.
- Kamera: Die Karte erscheint, sobald die Kamera erreichbar ist; das ist sie inzwischen. Pause, Fortsetzen und Abbrechen kommen weiterhin erst mit dem LAN-Modus des Druckers.

## 2026.12.130 – 23. Dezember 2026

- **Schwache Batterien nur noch in der Wartung.** Auf der Startseite steht nur noch „Batterie wechseln: …“ (Wartung, mit „Erledigt“), nicht mehr zusätzlich „Batterie schwach“ unter Heizwerk oder Lichtwerk. Die Zahl am Heizwerk-Symbol zählt sie nicht mehr. Die Handy-Nachricht „Batterie schwach“ bleibt (mit „Gewechselt“). Sie gehört jetzt zu Hauswerk/Wartung, auch unter Einstellungen › Benachrichtigungen, und zählt nicht doppelt.

## 2026.12.129 – 23. Dezember 2026

- Startseite: **Urlaubsmodus mit Palme.** Solange Urlaub ist, steht oben eine eigene Karte „Urlaubsmodus“ mit wiegender Palme. Sie zeigt den Namen des Zeitraums oder Kalendertermins, bis wann der Urlaub geht und wie viele Tage noch, die Urlaubstemperatur der Heizung und ob Lichtwerk Anwesenheit vortäuscht. Auf dem Handy steht sie über allem anderen, auf dem Tablet links unter der Begrüßung. Beginnt ein Urlaub in den nächsten 3 Tagen, erscheint sie gestrichelt als „Urlaub in Sicht · beginnt Sa., 3.1.“. Ein Tipp öffnet die Urlaubs-Einstellungen; Benutzer ohne Admin-Rechte sehen den Hausmodus. Der Knopf „Urlaub“ oben ist dann grün.

## 2026.12.128 – 23. Dezember 2026

- Urlaub: **Eigene Zeiträume zusätzlich.** Unter Einstellungen › Urlaub & Abwesenheit legst du beliebig viele Zeiträume an (Name optional, Von, Bis), etwa ein langes Wochenende, das nicht im Kalender steht. Sie gelten zusätzlich zum Schalter und zur Quelle (Zeitraum oder Kalender), auch bei Quelle „Aus“. Ein laufender Zeitraum ist grün markiert. Vergangene Zeiträume fallen beim Speichern weg.
- Im Heizwerk zeigt die Urlaubszeile Ende und Name des Zeitraums („bis 10.7.2027 · „Ostsee““). Protokoll und Status nennen den Grund („eigener Zeitraum „Ostsee““).

## 2026.12.127 – 22. Dezember 2026

- Wartung › Neues Ticket: **Vorauswahl bei „Wo“.** Unter dem Feld stehen die Räume aus Heizwerk, die Bereiche aus Home Assistant sowie Garten, Garage, Keller, Dach und Außen als Knöpfe; ein Tipp übernimmt den Ort, ein zweiter nimmt ihn wieder heraus. Beim Tippen ins Feld werden dieselben Orte vorgeschlagen, ein eigener Ort geht weiterhin. Das Notizfeld sieht jetzt aus wie die anderen Felder.

## 2026.12.126 – 22. Dezember 2026

- Neu: **Tickets in der Wartung.** Störungen, die Hauswerk selbst findet, bekommen ein Ticket: Heizkörper bleibt kalt, Entität oder Gerät nicht erreichbar, Aktion fehlt, Integration gestört, Rechner, Mäher-Verschleiß (Draht, WLAN, Akku). Verbrauchsteile und Pflege aus den Geräten (Filter, Messer, Batterien, Melder) sowie Garantie-Hinweise bleiben einfache Aufgaben. Über „Ticket“ meldest du außerdem selbst etwas.
  - **Status:** Offen, In Arbeit, Wartet oder Erledigt. Steht ein Ticket auf „Wartet“ (z. B. auf den Handwerker), erinnert Hauswerk nicht mehr daran; auf der Startseite und in den Zahlen taucht es nicht auf.
  - **Zuständig:** Jens, Julia oder niemand.
  - **Verlauf:** Notizen und Kosten (die Kosten zählen in die Wartungskosten des Jahres), dazu jeder Statuswechsel mit Zeit und Person.
  - **Wiederholung:** Meldet Hauswerk dasselbe Problem innerhalb von 30 Tagen nach dem Schließen erneut, öffnet sich das alte Ticket wieder („2× aufgetreten“). Ab dem 3. Mal kommt der Hinweis „Fachmann fragen?“.
  - **Von selbst erledigt:** Ein unberührtes Ticket schließt sich, wenn Hauswerk das Problem nicht mehr findet. Ist es „In Arbeit“ oder „Wartet“, bekommt es nur einen Vermerk.
  - **Benachrichtigung:** nur bei neuen oder wieder geöffneten Tickets. Viele auf einmal kommen als eine Nachricht. Die bisherigen Sammelmeldungen („Entität nicht verfügbar“ usw.) entfallen dafür. Beim ersten Start werden vorhandene Funde still übernommen.
  - **Erledigen:** „Quittieren“ an einem Fund erledigt auch sein Ticket.
  - **Wartung:** neue Karte „Tickets“ mit den offenen Tickets, „n wartet“ zum Aufklappen und „n erledigt“ als Liste. Funde mit Ticket stehen nicht mehr zusätzlich unter „Fällig“.

## 2026.12.125 – 22. Dezember 2026

- Behoben: **Diagnose herunterladen** (Geräte & Dienste › Hauswerk › ⋮) brach mit einem Fehler (TypeError) ab. Die Diagnose sammelt Entitäten jetzt robust ein. Geht in einem Modul trotzdem etwas schief, kommt die Diagnose trotzdem; die Ursache steht dann unter „fehler“.

## 2026.12.124 – 22. Dezember 2026

- Lüften: **„Lüftdauer je Raum“ ist anfangs zugeklappt.** Die Kopfzeile zeigt nur den Kurzstand (z. B. „9 Räume · 4 gelernt“). Ein Tipp klappt die Liste mit allen Räumen auf und wieder zu.

## 2026.12.123 – 22. Dezember 2026

- Heizwerk: **„Raumklima heute“ zugeklappt in einer Zeile.** Titel, Kurzfassung und die Knöpfe („Alle 9 Räume“, Hitzeschutz) stehen in einer Zeile; ist die Kurzfassung zu lang, wird sie gekürzt. Das spart auf dem Tablet eine ganze Kachelreihe. Auf dem Handy rückt die Kurzfassung darunter.

## 2026.12.122 – 22. Dezember 2026

- Behoben: **„Erledigt“ auf der Startseite** (auch auf dem Tablet) bei einem Punkt aus der Wartung, z. B. „Entität nicht verfügbar“, hat ihn nur auf der Startseite ausgeblendet; unter Wartung stand er weiter als fällig. Jetzt wird er auch in der Wartung bis morgen zurückgestellt. Ist das Problem dann noch da, kommt er wieder.
- Wartung: **3D-Drucker ohne Strom ist kein Fehler.** Ist die Steckdose des Druckers aus (Druckwerk), erscheinen seine Entitäten und sein Zubehör (z. B. AMS) nicht mehr als „Entität nicht verfügbar“ oder „Gerät offline“. Das gilt auch für die erste halbe Stunde nach dem Einschalten, bis er sich meldet.

## 2026.12.121 – 21. Dezember 2026

- Heizwerk: **Lüften nur noch in Räumen mit Fensterkontakt.** Räume ohne Kontakt bekommen keine Lüften-Empfehlung, keinen Lüft-Timer, kein „Fenster schließen“ und keine Nachricht mehr. Sie fehlen auch auf der Seite Lüften und in den Lüften-Schritten von „Raumklima heute“. In den Raum-Einstellungen sind die Lüften-Felder ausgeblendet; dort steht stattdessen ein Hinweis. Hat kein Raum einen Kontakt, verschwindet der Reiter Lüften ganz.

## 2026.12.120 – 21. Dezember 2026

- Lichtwerk: **„n nicht erreichbar“** öffnet jetzt eine Liste aller Leuchten, die sich nicht melden – mit Raum und seit wann. Darunter stehen weitere Störungen (schaltet nicht, Batterie schwach). Antippen öffnet die jeweilige Leuchte; bisher ging nur die erste auf.

## 2026.12.119 – 21. Dezember 2026

- Behoben: **„Gesehen“ bei „Waschmaschine fertig“** (Start › Zu tun) hatte gewirkt („Waschmaschine: Gesehen“), der Eintrag blieb aber stehen – das Panel bekam bis zu 30 Sekunden (bei stillstehendem Gerät länger) noch den alten Zustand aus dem Zwischenspeicher. Jetzt verschwindet er sofort; dazu wird die Nachricht auch aus der Glocke, von den Handys und aus Home Assistant genommen. Gilt ebenso für „Läuft noch“.

## 2026.12.118 – 21. Dezember 2026

- **Einheitliche Abzeichen an allen Modulen**: Eine gemeinsame Liste „Meldungen“ (Nachrichten der Glocke, „Zu tun“, offene Fenster, Notbetrieb, fällige Wartung) speist Navigation unten, Modul-Leiste (Tablet), „Mehr“ und Bildschirmschoner – überall dieselbe Zahl.
  - **Rote Zahl = Alarm** (Wasser, Rauch, Notbetrieb, amtliche Warnung, Druckfehler …), **orange Zahl = zu tun** (Fenster offen, Gerät fertig, Batterie, Wartung fällig …), **blauer Punkt = läuft** (heizt, Rollladen fährt, Gerät läuft, Saugroboter/Mäher unterwegs, Drucker druckt) – ohne Zahl. Bisher zeigte Heizwerk „2“ für zwei heizende Räume.
  - Vorschläge (Raumklima, Rollwerk-Vorschlag, „Automationen machen, was Hauswerk schon tut“, Updates) zählen nicht mehr.
  - „Mehr“ zeigt die Summe der Module darunter samt Wartung als Zahl statt eines Punkts.
- Benachrichtigungen › Anlässe: neue Einstellung **„Zahl am Modul“** je Anlass – Zahl, nur Punkt oder aus (in der Tabelle als Spalte „Zahl“).
- **Erledigt überall**: „Gesehen“ unter „Zu tun“ nimmt die gleichlautende Nachricht auch aus der Glocke (und von den Handys) und umgekehrt.

## 2026.12.117 – 21. Dezember 2026

- **Glocke = Benachrichtigungskanal „Glocke in Hauswerk“**: Die Glocke oben zeigt jetzt dieselben Nachrichten wie die Handys (statt der berechneten Hinweise) – mit Zeit, Modul und denselben Knöpfen („In 15 Min. erinnern“, „Ausgeräumt“ …). Unter Benachrichtigungen wählbar wie ein Handy: je Anlass an/aus. Einmalig bei allen Standard-Kanälen und eigenen Auswahlen ergänzt.
- **Synchron auf allen Geräten**: „Gesehen“ in der Glocke räumt die Nachricht auch auf den Handys und in Home Assistant weg (kommt erst wieder, wenn der Anlass vorbei war); ein Knopf am Handy oder Wegwischen dort entfernt sie aus der Glocke; ist der Anlass erledigt (Fenster zu …), verschwindet sie überall. „Alle gesehen“ für alles auf einmal. Die Glocke bekommt Nachrichten sofort – auch in der Ruhezeit, still.
- Tablet: „+n“ in der Zeile „Zu tun“ öffnet jetzt die Liste „Zu tun“ statt der Glocke.

## 2026.12.116 – 21. Dezember 2026

- Wartung: **Ausblenden** (Auge) bei „Gerät offline“, Integrationen, Reparaturen, Rechner-Hinweisen und nicht verfügbaren Entitäten brach mit „Ungültiger Wert bei hd_dev_ignore … does not match the expected pattern“ ab – geht jetzt; ausgeblendete Funde bleiben weg, bis du sie unter Wartung › Einstellen wieder einblendest. Die Liste „Ausgeblendet“ zeigt lesbare Namen („Gerät offline: Jonte“) statt Kennungen.

## 2026.12.115 – 20. Dezember 2026

- Heizwerk › Einstellungen › **Notbetrieb** (neu): an/aus, „kein neuer Wert seit“ (30–240 Min., bisher fest 60), „nicht erreichbar seit“ (5–60 Min., bisher fest 10) und die Temperatur, auf die die Thermostate ohne jeden Fühler regeln (16–22 °C, bisher fest 19 °C). Darunter, welche Räume gerade im Notbetrieb sind; ist einer aktiv, steht der Eintrag orange unter „Prüfen“.
- Je Raum abschaltbar: Raum › Regelung › „Notbetrieb, wenn der Raumfühler schweigt“ (z. B. für einen Fühler, der oft lange schläft).

## 2026.12.114 – 20. Dezember 2026

- Rollwerk: **Garagentor als Kachel** in derselben Größe wie die Rollläden – mit Garagentor-Bild (das Tor fährt im Bild mit der Öffnung hoch), Zustand („40 % offen“, „zu“, „öffnet“), „seit …“ und Auf/Stopp/Zu. Offen steht der Wert orange.
- **Tippen öffnet die Einzelheiten**: großes Bild, Öffnung in % (geschätzt aus der Fahrzeit bzw. vom Tor), letzte Richtung, Öffnungskontakt und Taster samt Zeit (findet Hauswerk über den Namen, z. B. „S_Garagentor Öffnung Links“, „A_Garagentor Links“), dazu die letzten 7 Tage: wie oft geöffnet, heute, zuletzt geöffnet/geschlossen und die letzten Fahrten.

## 2026.12.113 – 20. Dezember 2026

- Neue Aktion **„Termine jährlich wiederholen“** (`hauswerk.kalender_jaehrlich`): fasst ganztägige Einzeltermine mit gleichem Titel und gleichem Tag (z. B. „🎂 Smilla (6)“, „🎂 Smilla (7)“ …) zu einer Serie „jährlich“ zusammen und löscht die Einzeltermine. Mit „Nur anzeigen“ vorher prüfen. Für bearbeitbare Kalender wie den Lokalen Kalender.
- Geburtstage und Jahrestage als Serie: Das Alter steht nicht mehr im Titel, Hauswerk rechnet es aus „Jahrgang 2020“ bzw. „seit 1983“ in der Beschreibung – Termine, Bildschirmschoner, Startkachel und Briefing zeigen „Smilla (7)“ bzw. „Hochzeitstag (44.)“ im jeweils richtigen Jahr.

## 2026.12.112 – 20. Dezember 2026

- Einstellungen: Was zu prüfen ist, ist jetzt **orange markiert** – Balken links, Titel orange und darunter der Grund in einem Satz (z. B. „Keine Person gewählt – Abwesenheit und Heimweg funktionieren nicht“, „Vorlauf reicht nicht – 2,5 K fehlen“, „Funk stark ausgelastet“). Gilt in allen Modulen.
- Wetter stand unter „Prüfen“, sobald eine amtliche Wetterwarnung galt – das ist kein Einstellungs-Problem. Jetzt nur noch, wenn gar keine Wetter-Quelle da ist.

## 2026.12.111 – 20. Dezember 2026

- Handy-Kopf: Passt der Modulname mit der Schrift des Geräts nicht ganz hinein, wird er etwas kleiner geschrieben statt abgeschnitten (auch nach dem Drehen des Geräts).

## 2026.12.110 – 20. Dezember 2026

- Handy-Kopf: Logo, Wetter und Knöpfe etwas kleiner – auch lange Modulnamen („Kraftwerk“, „Druckwerk“) passen mit jeder Schrift ganz hinein.

## 2026.12.109 – 20. Dezember 2026

- **Neu gefunden** (Startseite): Passt etwas Neues aus Home Assistant zu Hauswerk, schlägt Hauswerk es mit einem Tipp vor – Kalender wie „Geburtstage“ (in Termine, Bildschirmschoner und Briefing zeigen), Garagentore (in Rollwerk aufnehmen) und Bediensperren an Thermostaten (Kindersicherung einrichten). ✕ blendet einen Vorschlag dauerhaft aus.
- **Suche findet jede Einstellung**: jetzt auch Beetwerk, Wachwerk, Putzwerk, Druckwerk und Netzwerk, je Raum Kindersicherung, Vorheizen und Fenster (springt in den richtigen Reiter) und jeder Anlass unter Benachrichtigungen. Andere Wörter für dasselbe: „Tor“ findet Garagentore, „Sperre“ die Kindersicherung, „Rollo“ Rollläden, „Lampe“ Licht, „Müll“ Abfall …
- **Knöpfe in Mitteilungen**: Gerät fertig („Ausgeräumt“, „Läuft noch“), Lüften („In 15 Min. erinnern“), Kindersicherung aufgehoben („Kindersicherung aus“), Wartung fällig („Ansehen“, „Morgen wieder“), Wartungstermin („Erledigt“), Druck abgebrochen/angehalten („Ansehen“), Mähroboter-Wartung („In 7 Tagen wieder“) – alle übrigen Hinweise mit „Gesehen“ (meldet sich dann nicht noch einmal, bis die Sache erledigt ist).
- **Handy-Ansicht** (alle 36 Seiten und 104 Einstellungs-Fenster bei 390 px geprüft): Zusammenfassungen in Einstellungen, „Zu tun“ und Kacheln zweizeilig statt abgeschnitten; im Kopf steht auf dem Handy nur der Modulname (vorher „Rollw…“); kleine Knöpfe (?, +, Hinzufügen, Links) mit größerer Tippfläche; Wetter-Anzeige im Kopf auf Einstellungsseiten ausgeblendet. Neuer Test, damit nichts mehr rechts herausragt.

## 2026.12.108 – 20. Dezember 2026

- Termine: **Geburtstage** bekommen ein eigenes Symbol (rosa Torte), Hochzeits- und Jahrestage einen Ring, Todestage eine Kerze – auf der Termine-Seite und im Bildschirmschoner. Erkannt am Titel (🎂, „Geburtstag“, 💍, „Hochzeit“, „Trauung“, 🕯️, „Todestag“) oder an einem Kalender mit „Geburt“ im Namen; ein Symbol vorn im Titel fällt dann weg.
- Morgen-Briefing: eigene Zeile **„Heute Geburtstag: Smilla (6), …“** (wichtiger als normale Termine), Hochzeits- und Todestage unter „Heute: …“; die übrigen Termine wie bisher unter „Termine“.

## 2026.12.107 – 20. Dezember 2026

- Heizwerk: **Kindersicherung** je Raum (Raum › Regelung). Hauswerk findet die Bediensperre an den Thermostaten des Raums (z. B. Homematic-IP-Wandthermostat, Heizkörperregler) und hält sie gesetzt – am Gerät lässt sich nichts verstellen, Hauswerk und die App regeln weiter. Hebt jemand die Sperre auf (CCU, App), sperrt Hauswerk sofort wieder und meldet es (neue Meldungsart „Kindersicherung aufgehoben“). Schalter aus → Sperre wird einmal aufgehoben. Die Raumkarte zeigt ein Schloss. Räume ohne Schalter werden nicht angefasst.

## 2026.12.106 – 20. Dezember 2026

- Rollwerk-Einstellungen am Handy: Die Rollladen-Karten waren einzeilig wie ein Szenen-Knopf – der Name nur ein Buchstabe („K..“). Jetzt zweizeilig: oben Fenster und Name (bei langen Namen über zwei Zeilen), darunter Stand („offen“, „30 %“), Profil und Hinweis-Symbole.

## 2026.12.105 – 20. Dezember 2026

- Garagentore lassen sich jetzt direkt finden: Auf der Rollwerk-Einstellungsseite steht neben „Rollladen hinzufügen“ die Kachel **„Garagentor hinzufügen“** (bzw. „Garagentore (1)“ mit den Namen). Sie öffnet die Auswahl der Tore; das Feld war bisher nur im versteckten Fenster „Welche Rollläden?“ erreichbar.

## 2026.12.104 – 20. Dezember 2026

- **Garagentore in Rollwerk.** Unter Rollwerk › Einstellungen › „Welche Rollläden?“ gibt es ein eigenes Feld „Garagentore“. Gewählte Tore erscheinen auf der Rollwerk-Seite als eigene Karte: Zustand („zu“, „offen · seit 10 Min.“, „öffnet gerade“), Öffnung in % mit Balken – aus der Position des Tors oder einem Sensor „<Name des Tors> Lage“ in % – und die Knöpfe Auf, Stopp, Zu.
- **Rollwerk fährt Tore nie selbst:** keine Zeiten, keine Beschattung, kein Hitze-, Sturm- oder Brandschutz (der Rauchalarm öffnet nur Rollläden), nicht im Tagesablauf. Das gilt auch für ein Tor (Geräteklasse garage oder gate), das versehentlich unter den Rollläden steht – es erscheint dann ebenfalls unter „Garagentore“ statt als Rollladen, auch nicht in den Raumkacheln der Startseite.

## 2026.12.103 – 20. Dezember 2026

- **Batterien: je Gerät genau ein Eintrag.** „Batterie wechseln“ kam bisher auf drei Wegen zustande (Geräte-Suche mit Battery Notes, eigener Batterie-Sensor des Geräts, Batterie-Prüfung von Heizwerk). Jetzt hat die Geräte-Suche Vorrang; ein Gerät, das Battery Notes kennt, kommt nicht zusätzlich über seinen eigenen Batterie-Sensor oder Heizwerk – und ein unter „Wartung aus den Geräten“ ausgeblendetes Gerät taucht auch auf diesen Wegen nicht mehr auf. Geräte ohne Battery Notes meldet weiter ihr eigener Sensor; ist die Geräte-Suche aus, übernehmen Sensoren und Heizwerk wie bisher.
- Aufgeräumt: zwölf gleiche Zahl-Umwandler in den Modulen und drei Varianten von „seit … Std./Tagen“ laufen über je einen gemeinsamen Helfer (der Funk-Wächter schreibt unter einer Stunde jetzt „seit kurzem“ statt „seit 0 Std.“).

## 2026.12.102 – 20. Dezember 2026

- **Schneller und sparsamer:**
  - Der Status der Module (Beetwerk, Wachwerk, Wartung, Putzwerk, Netzwerk, Kraftwerk …) wird nur noch neu berechnet, wenn sich das Modul selbst gemeldet oder gerechnet hat – nicht mehr bei jeder Tür, jedem Sensor und jeder Heizwerk-Berechnung für alle Module zugleich (vorher 6× pro Minute, je bis zu 50 ms). Ohne offenes Panel baut Heizwerk den Status gar nicht erst.
  - Meldungen ans Panel enthalten nur noch die geänderten Räume bzw. Teile eines Moduls statt des ganzen Bereichs (vorher bis 139 KB je Meldung).
  - Kommen mehrere Meldungen kurz nacheinander (Heizwerk, Licht, Rollläden nach einer Änderung), zeichnet das Panel nur einmal – am Tablet höchstens alle 2 Sekunden.
  - Kalender und Wettervorhersage halten die Minute nicht mehr auf (vorher bis zu 7 s): Was länger als 2 s braucht, läuft im Hintergrund fertig.
  - Rollwerk nutzt die Tagesvorhersage von Hauswerk, statt sie ein zweites Mal abzufragen.
- **Keine doppelten Meldungen mehr für ausgefallene Geräte:** Thermostate (Heizwerk), Leuchten (Lichtwerk) und Rollläden (Rollwerk) meldet nur noch das Modul selbst („… nicht erreichbar“) – die Wartung zeigt sie nicht zusätzlich als „Entität nicht verfügbar“ oder „Gerät offline“ (gelöschte Entitäten aber weiterhin). Geräte im Netz, die als „wichtig“ markiert sind, erscheinen nicht zusätzlich als „Gerät offline“; Repeater meldet nur noch Wachwerk (Internet & WLAN, nach 10 Min.), nicht zusätzlich die Netzwerk-Seite.

## 2026.12.101 – 20. Dezember 2026

- **Wartung überwacht die Technik** (neu unter Wartung › Einstellungen › „Technik überwachen“, alles einzeln abschaltbar):
  - **Integrationen und Reparaturen** (wie „HA Sentinel“): Startet eine Integration seit 30 Minuten nicht (Fehler beim Einrichten, „wird erneut versucht“, Migration fehlgeschlagen) oder braucht sie eine neue Anmeldung, erscheint „Integration gestört: …“ mit Grund und dem Weg zur Lösung. Offene Meldungen unter Einstellungen › Reparaturen kommen mit ihrem deutschen Titel als „Reparatur: …“ dazu (ignorierte nicht).
  - **Geräte offline** (wie „Device Sentinel“): Sind alle Entitäten eines Geräts seit 6 Stunden nicht verfügbar (einstellbar 1–24 Std.), erscheint „Gerät offline: …“ mit Raum. Geräte einer gestörten Integration erscheinen nicht zusätzlich; in der Geräte-Gesundheit ausgeblendete Geräte zählen nicht.
  - **Rechner von Home Assistant** (wie „System Monitor“): freier Speicher (unter 10 % bzw. 3 GB oder Prognose „voll in ca. … Tagen“ aus den Tageswerten), Größe der Datenbank (ab 3 GB) und ihr Wachstum (ab 100 MB pro Tag), dazu Arbeitsspeicher (ab 90 % für 30 Min.) und CPU-Temperatur (ab 80 °C für 15 Min.), wenn „System Monitor“ eingerichtet ist. Die aktuellen Werte stehen in den Einstellungen.
  - Gemeldet wird gesammelt – je Art eine Nachricht („Integration gestört“, „Gerät offline“, „Home-Assistant-Rechner“) und eine Zeile im Morgen-Briefing. „Erledigt“ gibt einen Tag Ruhe; ist das Problem behoben, verschwindet die Aufgabe von selbst.

## 2026.12.100 – 20. Dezember 2026

- **Heizwerk: Notbetrieb, wenn der Raumfühler schweigt.** Schickt der eingetragene Raumfühler seit 60 Minuten keinen neuen Wert (und meldet sich auch sonst nichts an seinem Gerät, z. B. Feuchte oder Funk) oder ist er seit 10 Minuten nicht verfügbar, regelt Heizwerk mit der Temperatur der Thermostate weiter, statt auf dem letzten Wert stehen zu bleiben. Misst auch kein Thermostat, regeln die Thermostate selbst auf feste 19 °C (Frostschutz, Urlaub, Abwesend, Sommerpause und Fensterpause bleiben, wie sie sind). Die Kalibrierung pausiert so lange. Beginn und Ende stehen im Protokoll, dazu eine Nachricht „Notbetrieb: Raumfühler schweigt“ (Benachrichtigungsart „Thermostat nicht erreichbar“); meldet der Fühler wieder, geht alles von selbst zurück.
- **Notbetrieb an den Raumkacheln sichtbar:** orange gestrichelter Rahmen, Symbol Thermometer mit Warnzeichen, Temperatur kursiv mit „≈“ – in Heizwerk mit Badge „Notbetrieb“ und „Wert vom Thermostat“ bzw. „feste 19 °C“, auf der Raumseite mit Hinweis (seit wann, welcher Fühler, warum), auf der Startseite mit „Notbetrieb“ unter der Temperatur.

## 2026.12.99 – 20. Dezember 2026

- Bildschirmschoner: Der Wetter-Satz („Heute bis 6 °C, heute Nacht …“) entfällt – neben dem Wettersymbol steht nur noch die aktuelle Temperatur, darunter die stündliche Vorhersage.

## 2026.12.98 – 20. Dezember 2026

- **Tagesablauf: was Hauswerk heute vorhat.** Neue Seite unter „Mehr“ › Tagesablauf (und als Karte „Hauswerk heute“ auf der Seite Termine): alle festen Schritte des Tages auf einer Zeitleiste – Heizzeiten je Raum (gleiche Zeiten zusammengefasst), gute Lüftzeiten, Rollläden öffnen/beschatten/schließen je Profil, Licht an/aus nach Uhrzeit oder Sonne, Standby aus und Überschuss-Geräte, Gießen und Mähen, Bildschirmzeit. Eine rote Linie zeigt „jetzt“, Vergangenes ist eingeklappt, oben steht der nächste Schritt; Filter je Modul. Ein Tipp auf einen Schritt öffnet das Modul.
- **Schritte für heute auslassen.** Rollladen öffnen, beschatten oder schließen, Licht an/aus, Standby aus, Start eines Überschuss-Geräts und das Gießen lassen sich mit „Auslassen“ für heute überspringen – gilt für alle Geräte bis Mitternacht, steht im Protokoll und lässt sich mit „wieder an“ zurücknehmen.
- **Wartung prüft auch deine Automationen, Skripte und Dashboards** (wie die Integration „Watchman“): Entitäten, die dort stehen und gelöscht oder umbenannt sind (nach 30 Min.) bzw. seit einem Tag nicht verfügbar, erscheinen als „Entität nicht verfügbar“ mit Ort (z. B. „Automation › Klingel“, „Dashboard › Übersicht“). Aktionen, die es nicht mehr gibt (z. B. eine Nachricht an ein altes Handy), melden sich gesammelt als „Aktion fehlt“ – als Aufgabe, Nachricht und Zeile im Morgen-Briefing. Ausgeschaltete Automationen und Templates zählen nicht. Abschaltbar unter Wartung › Einstellungen › „Auch Automationen, Skripte und Dashboards prüfen“.

## 2026.12.97 – 20. Dezember 2026

- Nicht verfügbare Entitäten werden gesammelt gemeldet: im Morgen-Briefing eine Zeile „Entität nicht verfügbar: Fensterlampe Küche, Fensterlampe Wohnzimmer, …“ (statt bei jeder einzeln „Entität nicht verfügbar:“ unter „Wartung fällig“), als Nachricht eine gemeinsame „Entität nicht verfügbar“ mit allen Namen – kommt eine dazu oder fällt eine weg, ersetzt eine neue Nachricht die alte.

## 2026.12.96 – 19. Dezember 2026

- Mesh-Grafik: Switches (z. B. der PoE-Switch), die die FRITZ!Box in ihrer Mesh-Übersicht mit aufführt, erscheinen nicht mehr als Repeater – dort stehen nur noch echte Mesh-Repeater.

## 2026.12.95 – 19. Dezember 2026

- **Wartung meldet nicht verfügbare Entitäten.** Ist eine Entität, die in Hauswerk eingetragen ist (Wetterquelle, Raumfühler, Thermostate, Rollläden, Sensoren in allen Modulen), seit 30 Minuten nicht verfügbar oder gelöscht, erscheint in Wartung die Aufgabe „Entität nicht verfügbar: …“ – mit Entitäts-ID, seit wann und wo sie genutzt wird (z. B. „Hauswerk › Wetterquelle“, „Heizwerk › Raum Bad“). Dazu kommt eine Nachricht über Benachrichtigungen › Wartung. Ist die Entität wieder da, verschwindet die Aufgabe von selbst; „Erledigt“ gibt einen Tag Ruhe. Abschaltbar unter Wartung › Einstellungen › „Vergebene Entitäten prüfen“.

## 2026.12.94 – 19. Dezember 2026

- **Bildschirmschoner mit stündlicher Wettervorhersage.** Unter dem Wetter-Satz stehen die nächsten 8 Stunden: Uhrzeit, Wettersymbol (nachts Mond), Temperatur und Regenrisiko ab 20 % in Blau. Im Nachtmodus „schwarz“ bleibt es bei der kleinen Uhr.

## 2026.12.93 – 19. Dezember 2026

- Einstellungen › Benachrichtigungen öffnen nach dem Schließen wieder auf der ersten Seite statt dort, wo man zuletzt war.

## 2026.12.92 – 18. Dezember 2026

- **Heizwerk: „Heizkörper bleibt kalt“ je Raum abwählbar.** Unter Raum › Regelung „Melden, wenn der Heizkörper kalt bleibt“ ausschalten – dann gibt es für diesen Raum keinen Hinweis unter „Zu tun“, keine Nachricht und keine Aufgabe „Heizkörper entlüften“ mehr. Schneller Weg: in der Wartungs-Aufgabe „Heizkörper entlüften“ › „Für diesen Raum gar nicht mehr melden“. Die anderen Räume werden weiter überwacht.

## 2026.12.91 – 18. Dezember 2026

- **Unter der Uhr festlegen.** Hauswerk › Tablet › „Unter der Uhr · alle Tablets“: Warnungen aus welchen Bereichen, dazu auf Wunsch „Zu tun“ (Fehler, Wartung), Raumklima, Bildschirmzeit und weitere Hinweise; höchstens 1–4 Zeilen; nachts „Akutes und Neues“, „wie tagsüber“ oder „nur Akutes“ – mit Vorschau, was gerade dort stünde. Akutes (Sturm, Regen bei offenem Fenster, Rauch, Wasser, Alarm) steht immer da.
- **Quittieren gilt für alle Geräte.** Was am Tablet (lange drücken) oder im Panel („Erledigt“) quittiert wird, speichert Hauswerk zentral – alle Tablets, Handys und das Panel blenden es bis Mitternacht aus. Die passende Nachricht wird auf den Handys zurückgezogen und bis zur Erledigung nicht wiederholt. In „Zu tun“ steht es ausgegraut mit „quittiert von …, Gerät, Uhrzeit“ und „wieder anzeigen“. Akutes lässt sich nur 15 Min. ausblenden. Zahlen im Untertitel („seit 2 Std.“ → „seit 3 Std.“) heben das Quittieren nicht mehr auf.
- Nachrichten an die Home-Assistant-App tragen jetzt immer eine Kennung (tag): eine neue Fassung ersetzt die alte, statt sich zu stapeln.

## 2026.12.90 – 16. Dezember 2026

- **Bildschirmzeit.** Netzwerk › Einstellungen › Bildschirmzeit: Geräte (z. B. Alexa, Kamera oder Tablet im Kinderzimmer) bekommen abends kein Internet mehr und morgens wieder – mit eigenen Zeiten fürs Wochenende (Freitag-/Samstagabend und Samstag-/Sonntagmorgen). Hauswerk schaltet die Kindersicherung der FRITZ!Box (FRITZ!Box Tools) nur beim Wechsel; wer dazwischen von Hand freigibt, bleibt so bis zum nächsten Wechsel. Karte auf der Netzwerk-Seite mit „gesperrt bis 07:00“ bzw. „frei bis 19:30“ und Knopf „+30 Min.“ – ohne Admin-Rechte einmal am Tag, auch am gesperrten Wand-Tablet.
- **Funk-Wächter (Homematic).** Neue Karte auf der Netzwerk-Seite: Auslastung (Duty Cycle) von Zentrale und Router als Balken mit Warngrenze, Funkstörung (Carrier Sense), Verlauf 24 Std., Geräte am eigenen Funk-Limit und Funk-Geräte, die seit 3 Std. nicht antworten. Dazu Hinweise unter „Zu tun“ und Nachrichten (neue Art „Funk-Wächter“): ab 80 % für 5 Min. „fast am Limit“ (mit dem, der am meisten funkt), ab 98 % „voll“, Störung ab 20 %. Einstellbar unter Funk-Auslastung (Warnen ab, Wächter an/aus).

## 2026.12.89 – 16. Dezember 2026

- Mesh-Karte: Erklärtext unter der Grafik ersetzt durch eine kurze Legende (Download, Upload, LAN, WLAN, schwach, offline).

## 2026.12.88 – 16. Dezember 2026

- **Mesh live wie der Energiefluss in Kraftwerk.** Die Mesh-Karte unter Netzwerk zeigt jetzt Internet → FRITZ!Box → Repeater als runde Knoten mit Leuchtpunkten auf den Leitungen: oben Download (hinunter) und Upload (hinauf), Tempo und Zahl der Punkte nach dem aktuellen Durchsatz; zu den Repeatern Tempo nach Verbindungsrate, Punkte nach Zahl der Geräte. WLAN-Strecken gestrichelt, schwache gelb, offline rot und ohne Punkte. Die Werte laufen live mit (alle paar Sekunden, ohne die Seite neu aufzubauen). Internet antippen öffnet den Durchsatz-Verlauf, ein Repeater seine Geräte.

## 2026.12.87 – 16. Dezember 2026

- **Netzwerk: Internet je Gerät.** Im Gerätefenster gibt es „Internetzugang: erlaubt / gesperrt“ – schaltet die Kindersicherung der FRITZ!Box über die Schalter der Integration FRITZ!Box Tools (nach MAC zugeordnet). Im Heimnetz bleibt das Gerät erreichbar. Neuer Filter „Kein Internet“, Eintrag im Protokoll.
- **Verschwundene Geräte:** Geräte, die die FRITZ!Box seit Wochen nicht mehr gesehen hat, stehen als Hinweis unter „Zu tun“ und im neuen Filter „Verschwunden“ – mit Tipp, sie in der FRITZ!Box zu löschen.
- **Durchsatz-Verlauf:** Hauswerk sammelt jetzt Stundenwerte (Mittel und Spitze, 7 Tage). Im Fenster „Internet“ als Balken für 24 Stunden oder 7 Tage.
- **Wochenbericht:** neue Zeile „📶 Netzwerk“ mit neuen Geräten und Internet-Ausfällen der Woche.
- Backup nicht auf dem NAS angekommen steht jetzt auch unter Netzwerk › Zu tun.

## 2026.12.86 – 15. Dezember 2026

- **Raumklima-Empfehlung.** Heizwerk bewertet Lüften, Sonne und Rollläden jetzt gemeinsam: je Raum ein Satz für heute aus Stunden-Vorhersage, Sonnenstand auf die Fensterseite, Innen- und Außentemperatur und Feuchte. Im Sommer z. B. „Bis 9 Uhr lüften, ab 10 Uhr Rollläden zu (Sonne aufs Fenster), ab 21 Uhr wieder auf“, im Winter „Sonne 11–15 Uhr: Rollläden offen lassen, wärmt mit · Lüften am besten um 14 Uhr (wärmste trockene Stunde)“. Steht als Karte „Raumklima heute“ in Heizwerk und als Hinweis auf der Startseite; einstellbar unter Heizwerk › Lüften › Raumklima (Hitzeschutz ab Tageshöchstwert, Standard 26 °C).
- **Hitzeschutz durch Rollwerk (optional).** Unter Rollwerk › Einstellungen › Hitzeschutz: An heißen Tagen fährt Rollwerk die Rollläden eine halbe Stunde, bevor die Sonne aufs Fenster kommt, auf die Beschattungs-Stellung und danach wieder auf. Von Hand gefahren, Szene, Sturm und offene Tür gehen vor. Der Wochenbericht zeigt, ob es gewirkt hat (Höchstwert innen gegen außen).
- **Backup-Wächter:** In der Update-Übersicht und vor dem Installieren steht, wie alt das letzte Backup ist (Warnung ab 7 Tagen, bei Fehlschlag oder fehlendem Ziel). Die Backup-Karte zeigt je Ziel, ob das neueste automatische Backup angekommen ist (z. B. auf dem NAS); fehlt es, kommt ein Hinweis im Sicherheits-Check und im Wochenbericht.

## 2026.12.85 – 13. Dezember 2026

- **Rollwerk: Szenen für heute.** Ein Tipp hält ausgewählte Rollläden in einer Stellung bis zur Uhrzeit – liegt sie schon hinter uns, bis morgen: „Kino“ (Wohnzimmer zu bis 23:00), „Ausschlafen“ (Schlafzimmer zu bis 10:00), „Gäste“ oder eigene. Danach fährt Rollwerk wieder nach Plan; vorzeitig beenden mit einem zweiten Tipp. Sturm, Hagel, Erzwingen und eine offene Tür gehen vor. Knöpfe oben auf der Rollwerk-Seite (auch am gesperrten Tablet), anlegen unter Rollwerk › Einstellungen › Szenen für heute.
- **Rollwerk lernt aus Handkorrekturen.** Öffnest du morgens an mindestens 4 Tagen in 3 Wochen von Hand mindestens 15 Minuten früher als geplant – bzw. schließt abends früher –, schlägt Rollwerk die frühere Zeit fürs Profil vor (werktags und Wochenende getrennt), z. B. „Öffnen frühestens 06:15 statt 07:00“. Übernommen wird nur auf Knopfdruck; „Nein“ = 30 Tage Ruhe. Abschaltbar unter Rollwerk › Einstellungen.
- **Motor-Wächter:** Fährt ein Rollladen deutlich langsamer als anfangs (mind. 20 % und 3 s), steht er jetzt als Aufgabe in der Wartung („Rollladen prüfen: …“, mit Fahrtenzähler); „Erledigt“ misst die Fahrzeit neu. Die Kalibrier-Übersicht zeigt die Fahrten je Rollladen.

## 2026.12.84 – 13. Dezember 2026

- **Gesperrtes Tablet sperrt jetzt zentral.** Bisher waren nur einzelne Knöpfe ausgeblendet; was übrig blieb, ließ sich auslösen (z. B. Updates installieren, wenn das Tablet als Admin angemeldet ist). Jetzt prüft Hauswerk jeden Tipp: Erlaubt sind ansehen, blättern und bedienen – Anwesenheit/Urlaub, Licht, Rollläden, Raumtemperatur, Saugroboter starten, Checklisten abhaken, „Garten belegt“. Alles andere (Einstellungen, Netzwerk/NAS wecken, Updates, Automationen, Alarmanlage, Wartung bearbeiten) erst nach dem Entsperren (3 Sek. aufs Hauswerk-Logo).
- **System-Aktionen nur für echte Admins:** NAS wecken und Netzwerk-Geräte merken, Updates installieren, Automationen ausschalten, Sicherung, Leistung zurücksetzen und Start-Dashboard – auch wenn „Alle Benutzer dürfen ändern“ eingeschaltet ist, sind diese Knöpfe für Benutzer ohne Admin-Rechte ausgeblendet; „Automationen aufräumen“ prüft das jetzt auch auf dem Server.

## 2026.12.83 – 13. Dezember 2026

- **Sicherheits-Check: „Kein Backup gefunden“, obwohl es Backups gibt.** Der Check kannte nur die englisch benannten Backup-Sensoren; in einem deutschen Home Assistant heißt der Sensor `sensor.backup_letztes_erfolgreiches_automatisches_backup`. Jetzt werden beide erkannt.
- **Auch von Hand erstellte Backups zählen:** Hauswerk liest zusätzlich alle Backups aus dem Backup-Manager von Home Assistant (die Sensoren kennen nur automatische). Gilt für den Sicherheits-Check und die Backup-Karte unter Netzwerk; ein von Hand nachgeholtes Backup beendet auch die Meldung „Backup fehlgeschlagen“.

## 2026.12.82 – 13. Dezember 2026

- **Batteriewechsel selbst erkennen:** War eine Batterie schwach (Battery Notes) und ist danach deutlich voller, trägt Hauswerk „Batterie ersetzt“ in Battery Notes ein und schließt die Aufgabe – Quittieren unter Wartung ist nicht mehr nötig. Erkannt wird der Wechsel am Ereignis „Ladestand gestiegen“ von Battery Notes (sofort) bzw. wenn der Ladestand um mindestens 30 Prozentpunkte gestiegen ist und eine Stunde so bleibt; bei Geräten, die nur „fast leer“ melden, nach 6 Stunden ohne „fast leer“. Nur nach mindestens 30 Min. „Batterie schwach“ – kurzes Flattern zählt nicht. Hat Battery Notes den Wechsel schon selbst eingetragen, drückt Hauswerk nicht noch einmal. Jeder Wechsel steht im Protokoll; abschaltbar unter Wartung › Einstellungen.

## 2026.12.81 – 13. Dezember 2026

- **Automationen aufräumen:** „Ausschalten“ und „Passt so“ gingen nicht („expected str at 'id'“) – das Feld hieß wie die Nachrichten-Nummer von Home Assistant. Behoben; die Vorschau prüft das jetzt bei jedem Aufruf.
- Fehlermeldungen von Home Assistant (englisch) erscheinen nicht mehr mit grünem Häkchen.

## 2026.12.80 – 13. Dezember 2026

- **Neu: Automationen aufräumen** (Einstellungen › Hauswerk › System). Hauswerk findet eingeschaltete Home-Assistant-Automationen, die Geräte benutzen, um die sich Hauswerk schon kümmert – Heizkörper (Heizwerk), Rollläden, Leuchten, Klingel, Gong und Klingel-Licht (Wachwerk), Saugroboter und Garage, Mähroboter und Bewässerungsventile, Überschuss-Steckdosen, Drucker-Steckdose – auch über Geräte-Auslöser. Je Automation steht, was Hauswerk damit macht; „Ausschalten“ deaktiviert sie, „Passt so“ blendet sie aus, „ansehen“ öffnet den Editor. Hauswerk schaltet nichts von selbst ab. Unter „Zu tun“ als Info.
- **Grundlast & Monat** auf der Kraftwerk-Startseite: Grundlast nachts in W und €/Jahr, welche gemessenen Geräte nachts laufen (1–5 Uhr, Median 7 Nächte) und der Rest ohne Messung, Netzbezug des Monats bisher und hochgerechnet aufs Monatsende (Schnitt der letzten 7 Tage, mit Strompreis aus dem Energie-Dashboard). Täglich neu berechnet.
- **Draußen sichern:** Bei Sturmböen oder Gewitter (Warnung oder Vorhersage) kommt einmal am Tag eine Checkliste – Gartenmöbel, Sonnenschirm, Trampolin, Pool, Mülltonnen; beim ersten Frost der Saison einmal „winterfest machen“ – Außenwasserhahn, Gartenleitung, Bewässerung, Kübelpflanzen, Pool. Als Nachricht (mit „Alles erledigt“) und als Karte unter Wachwerk zum Abhaken, unter „Zu tun“ als Info. Die Punkte sind frei einstellbar (Wetter-Schutz bzw. Frost, UV & Hitze).

## 2026.12.79 – 13. Dezember 2026

- **Internet-Kachel:** zeigt jetzt „online“ bzw. „offline“ statt „da“/„weg“ (auch im Fenster „Internet“).

## 2026.12.78 – 13. Dezember 2026

- **Klingel: weitere Gongs.** Unter Wachwerk › Klingel › Gong lassen sich weitere Gongs wählen, die beim Klingeln mitklingeln – z. B. der Funkgong im Garten. Gefundene Gongs stehen als Vorschlag zum Antippen da. Schalter werden nach der eingestellten Dauer wieder ausgeschaltet; Sirenen, Knöpfe und Skripte gehen auch. Ruhezeit und „Gong aus, wenn …“ gelten für alle Gongs.
- **„Klingel testen“:** löst Gong, weitere Gongs und Licht einmal aus – ohne Nachricht, ohne Zählung und ohne Zeitmessung; vorher wird gespeichert. Praktisch, um beim Funkgong den richtigen Kanal (Ton bzw. LED) zu finden.

## 2026.12.77 – 13. Dezember 2026

- **Neu: Morgen-Briefing.** Jeden Morgen eine Nachricht mit dem, was heute im Haus wichtig ist – aus allen Modulen: Warnungen und was nachts war (Klingel, Stromausfall, Melder), Wetter (Regen ab wann, Glätte, Sturm), Termine, offene Fenster und Lüften, Sonnenstrom und fertige Geräte, Müll und fällige Wartung, Garten, Putzen sowie Drucker, NAS-Backup und Updates.
  - Höchstens 6 Zeilen, das Wichtigste zuerst (Warnungen → zu tun → Info), der Rest als „+n weitere in Hauswerk“.
  - Einstellungen › Hauswerk › Alltag › **Morgen-Briefing**: Uhrzeit (am Wochenende auf Wunsch später), Bausteine an/aus, Empfänger mit lesbaren Namen, im Urlaub pausieren.
  - **Live-Vorschau** „So sähe es heute aus“ – fällt ein Baustein weg, steht der Grund klein darunter (z. B. „kein Termin-Kalender gewählt“). „Probe senden“ speichert vorher.
  - Kommt zur gewählten Uhrzeit auch in der Ruhezeit; nach einem Neustart wird bis zu 3 Std. nachgeholt. Unter Benachrichtigungen als eigene Art „Morgen-Briefing“.
  - Standardmäßig aus – einmal einschalten.

## 2026.12.76 – 12. Dezember 2026

- **„Zuletzt“ und „Heute“ aufgeräumt:** Gleiche Einträge direkt hintereinander werden zu einer Zeile mit „×6“ gebündelt; frische Zeiten stehen relativ da („gerade“, „vor 5 Min.“), ältere wie bisher mit Uhrzeit (Putzwerk, Druckwerk, Wachwerk).
- **Fortschrittsbalken in den Kacheln:** Die Druckwerk-Kachel zeigt den Druckfortschritt, die Kraftwerk-Kachel das laufende Gerät mit der frühesten Fertigzeit (Waschmaschine, Trockner …) als schmalen Balken am unteren Rand.
- **„Nichts zu tun“ freundlicher:** Ist nichts offen, zeigt die Startseite (Handy und Tablet) ein kleines Haus mit Häkchen und einen Satz zur Tageszeit statt eines leeren Kastens – ebenso die Listen „Zu tun“.
- **Darstellung entschlackt:** Akzentfarbe und Hintergrund (Muster, Tageszeit, Schlicht) sind entfallen – im aktuellen Layout hatten sie keine bzw. kaum Wirkung; die Farben kommen aus dem Design und den Modulen. Design, Kopfzeile und Größe bleiben.

## 2026.12.75 – 12. Dezember 2026

- **Putzwerk: Garage wird nur einmal geschlossen.** Meldete das Tor nach dem Schließ-Befehl noch ein paar Sekunden „offen“, hat jede neue Zustandsmeldung (Roboter, Tor, Minutentakt) den Befehl erneut geschickt – „Garage schließt – Roboter in der Station“ stand dann mehrfach unter „Zuletzt“. Jetzt geht der Befehl einmal raus; meldet das Tor nach 3 Min. immer noch offen, wird einmal nachgefasst. „Schließen“ von Hand geht weiterhin jederzeit.
- **Verlauf ohne Doppel:** Dieselbe Meldung innerhalb von 2 Min. erscheint unter „Zuletzt“ nur einmal.

## 2026.12.74 – 12. Dezember 2026

- **Lebendigeres Layout** – leise Bewegung, die etwas bedeutet (alles aus bei „Bewegung reduzieren“, Animationen nur auf der sichtbaren Seite):
  - **Energiefluss:** Zusätzlich zu den laufenden Linien wandern Leuchtpunkte die Leitungen entlang – je mehr Watt, desto schneller und desto mehr Punkte.
  - **Laufende Geräte:** Waschmaschine und Trockner wackeln, die Spülmaschine wippt, andere Geräte pulsieren; der Fortschrittsring des 3D-Druckers glüht, der Saugroboter fährt im Putzwerk-Kopf hin und her; aktive Module „atmen“ auf der Startseite.
  - **Weiche Zahlen:** Geänderte Werte (°C, W, %, Anzahl) zählen weich zum neuen Wert und leuchten kurz auf.
  - **Mini-Verläufe:** Raum-Kacheln mit eigenem Temperaturfühler und die Kraftwerk-Kachel zeigen die letzten 24 Stunden als kleine Kurve (aus der Home-Assistant-Historie, alle 10 Min. neu).
  - **Modulfarben:** Jede Modulseite hat einen dezenten Farbschein ihres Moduls im Hintergrund.
  - **Tageszeit und Wetter:** Die Startseite färbt sich morgens warm, tagsüber hell, abends violett-orange und nachts tiefblau mit feinen Sternpunkten. Bei Regen bzw. Schnee fällt in der Wetterkarte und im Bildschirmschoner leiser Regen bzw. Schnee.
  - **Begrüßung:** „Guten Abend, Jens – Haus warm (21,1°), alle Türen zu, Trockner fertig um 19:40, 2 Sachen zu tun.“ unter der Uhr.
  - **Gefühl:** Seiten und Fenster gleiten weich herein, Knöpfe geben beim Antippen nach, Bestätigungen kommen mit Häkchen.

## 2026.12.73 – 12. Dezember 2026

- **Netzwerk ist ein eigenes Backend-Modul** (`netzwerk_modul.py`): eigener Speicher (`hauswerk.netzwerk`), eigener Minutentakt, eigene Statusmeldung (`netzwerk`). Beim ersten Start ziehen bekannte Geräte, Soll-Netz, „wichtig“, NAS-Verlauf und Weckrufe automatisch aus dem Wachwerk-Speicher um. Die Schalter bleiben in den Wachwerk-Einstellungen (nichts neu einstellen); Internet-Ausfälle misst weiter Wachwerk (Haus-Technik).
- **Weniger Daten je Aktualisierung:** Das Panel bekommt nach der ersten vollen Meldung nur noch die Bereiche, die sich geändert haben (z. B. nur Wachwerk, wenn eine Tür aufgeht). Prüfsummen werden einmal je Meldung für alle offenen Panels berechnet. Ältere, noch zwischengespeicherte Panels bekommen weiter den vollen Status.
- **Doppelte Arbeit vermieden:** Der Sicherheits-Check nimmt NAS- und Backup-Stand aus dem letzten Einlesen statt alles noch einmal zu lesen; Wake-on-LAN-Knöpfe und abgeschaltete Platten-Sensoren werden höchstens jede Minute gesucht statt bei jeder Statusmeldung. Im Panel werden Hinweise und „Zu tun“ je Stand nur einmal berechnet (vorher bis zu achtmal je Bild).
- **Schnellere Prüfung:** Die Panel-Klicktests laufen auf GitHub auf drei Läufern parallel (`--shard=K/N`); die übrigen Tests getrennt davon.

## 2026.12.72 – 12. Dezember 2026

- **„Zu tun“ überall gleich:** Auf der Startseite (Handy und Tablet) ersetzt die Karte „Zu tun“ den Kasten „Jetzt wichtig“ und die Warnungs-Kapsel – mit Punkten aus **allen** Modulen, je Zeile mit dem Logo des Moduls, Zähler und „alle n“. In jedem Modul steht unter den Reitern an derselben Stelle eine Zeile „Zu tun“ für dieses Modul (+n öffnet alle). Startseite, Modul-Zeilen, Bildschirmschoner und Modul-Badges zählen aus derselben Quelle (inkl. Haus-Technik, Netz, NAS, Backup).
- **ⓘ in jedem Modul** am Ende der Reiterleiste: kurze Erklärung, wie das Modul arbeitet. Lange Erklärsätze auf den Seiten (z. B. Lichtwerk-Bericht, Druckwerk Pause/Abbrechen, Netzwerk) stehen jetzt dort.
- **Einstellungen entrümpelt:** je Modul höchstens 6 Einträge sichtbar (plus „Prüfen“), der Rest unter **„Mehr“** (früher „Feinheiten“). „Internet, WLAN & Strom“ ist von Wachwerk zu Netzwerk umgezogen.
- **Namen ohne Seriennummer überall:** Entitäten wie „P2S_22E8BJ661300375 Druckfehler“ heißen im ganzen Panel „Bambu Lab P2S Druckfehler“ (eigener Gerätename bzw. Hersteller + Modell).
- Aufgeräumt: ungenutzte automatische Spaltenverteilung entfernt (alle Tablet-Seiten haben feste Spalten bzw. Kachelraster).

## 2026.12.71 – 12. Dezember 2026

- **Bildschirmschoner am Tablet:** Modul-Symbole erscheinen nur noch, wenn im Modul ein Fehler vorliegt – als Logo mit roter Zahl (Anzahl der Fehler), wie ein App-Badge. Keine Werte mehr wie „heizt 6“, „85 W“ oder Rollläden offen/zu. Ohne Fehler steht dort ruhig „Alles in Ordnung“.
- Als Fehler zählen Störungen und Warnungen: Geräte nicht erreichbar, Batterie schwach, Heizkörper bleibt kalt, Thermostat übernimmt nicht, Licht schaltet nicht, Funk ausgelastet, Melder-/Wasser-/Rauchalarm, Geräte-Probleme der Haus-Technik, Internet/Repeater/wichtige Geräte offline, NAS aus bzw. Plattenproblem, Backup fehlgeschlagen. Nicht als Fehler: Gerät fertig, Lüften, Müll, Updates, fällige Wartung.

## 2026.12.70 – 12. Dezember 2026

- **Wachwerk am Wand-Tablet aufgeräumt:** feste Spalten statt automatisch verteilter Karten – **Schutz** (Alarmanlage oben, Türen & Tore, Melder) · **Draußen** (Wetter & Warnungen, Klingel, Garten-Wache) · **Haus & System** (Haus-Technik, Sicherheits-Check, Heute). Innerhalb jeder Spalte rückt Auffälliges nach oben; Ruhiges bleibt eingeklappt. Bei schmalen Tablets zwei Spalten.
- Pollenflug erscheint am Tablet nur noch, wenn Pollen fliegen; die Reaktionszeit der Klingel nur, wenn sie auffällig ist (sonst im Klingel-Fenster).
- Geräte-Probleme ohne Seriennummer im Namen: aus „P2S_22E8BJ661300375 Druckfehler“ wird „Bambu Lab P2S Druckfehler“ (Hersteller und Modell bzw. eigener Gerätename) – in Haus-Technik, Kopfzeile, Protokoll und Nachrichten. Eine eigene Bezeichnung in Wachwerk gewinnt weiterhin.

## 2026.12.69 – 11. Dezember 2026

- Wand-Tablet: Seit Netzwerk dazugekommen ist, passte die Modul-Leiste links auf manchen Bildschirmen nicht mehr in die Höhe – oben fehlte „Start“, unten war das Zahnrad abgeschnitten. Die Leiste misst jetzt nach und rückt bei Bedarf enger zusammen (Tasten bleiben 60 px hoch), bei sehr wenig Höhe ohne Namen. Gilt auch beim Drehen des Tablets.

## 2026.12.68 – 11. Dezember 2026

- **Neues Modul Netzwerk** (eigenes Logo, Platz 9 in der Modulleiste, Startkachel „45 online · 2 zu tun“): Seiten **Übersicht · Geräte · Server** unter /hauswerk/netzwerk/…, eigene Einstellungen (Einstellungen › Netzwerk) und eigene Gruppe in den Benachrichtigungen („Internet & WLAN“, „NAS & Backups“) sowie im Protokoll. Die Netzwerk-Seite unter Wachwerk entfällt; die alte Adresse /hauswerk/wachwerk/netzwerk leitet weiter.
- Nachrichten zu Netz und NAS kommen mit dem Netzwerk-Logo und öffnen die neue Übersicht.
- Reiter-Badges: Übersicht (zu tun bzw. offline), Geräte (neu), Server (aus bzw. prüfen).

## 2026.12.67 – 11. Dezember 2026

- **Netzwerk-Seite aufgeräumt:** drei Reiter **Übersicht · Geräte · Server** statt einer langen Seite.
- **Übersicht:** vier Kacheln (Internet, Geräte, Mesh, NAS – antippen führt in den Bereich, Internet zeigt Durchsatz, Leitung und Ausfälle), eine Karte **„Zu tun“** statt einzelner Hinweiskarten (Internet weg, wichtige Geräte offline, NAS aus mit „Aufwecken“, NAS-Hinweise, Backup, neue Geräte mit „Kenne ich“, falsches Netz, Repeater-Hinweis, schwache Verbindungen; vier sichtbar, Rest aufklappbar), Mesh und eine kurze NAS-Kachel.
- **Geräte:** Suchfeld (Name, IP, Hersteller), Filter inkl. „Schwach“, nach Knoten gruppiert (FRITZ!Box, Repeater …) und einklappbar, Offline-Geräte als eine eingeklappte Gruppe. Mesh-Knoten antippen zeigt nur dessen Geräte.
- **Server:** NAS ausführlich und Backups.
- Erklärungen (Mesh-Linien, Schwellen, Platten-Tipp, Prognose) stehen hinter ⓘ statt auf der Seite.

## 2026.12.66 – 11. Dezember 2026

- **NAS aufwecken (Wake-on-LAN):** Ist der NAS aus bzw. nicht erreichbar, zeigt die NAS-Kachel „Aufwecken“; dieselbe Aktion steckt in der Nachricht „… nicht erreichbar“. Hauswerk drückt den Knopf der Integration „Wake on LAN“ für die MAC des NAS (sonst Dienst `wake_on_lan.send_magic_packet`) und meldet „ist wach“ bzw. nach 5 Min. „reagiert nicht“ (mit Hinweis auf die Einstellung im QNAP).
- **Mesh** auf Wachwerk › Netzwerk: FRITZ!Box, Repeater und Switch als Baum – wer hängt woran, LAN (durchgezogen) oder WLAN (gestrichelt) mit Mbit/s, Geräte je Knoten. Hinweis, wenn viele Geräte an einem per WLAN angebundenen Repeater hängen.
- **Schwache Verbindungen:** WLAN-Geräte unter 20 Mbit/s bzw. 40 % Qualität mit Repeater, Band und Tipp; antippen öffnet das Gerät.

## 2026.12.65 – 11. Dezember 2026

- NAS-Kachel neu gestaltet: der NAS von vorn mit seinen Schächten – je Platte Zustands-LED, Typ (SSD, WD Red, WD Green …) und Temperatur, leere Schächte gestrichelt, auffällige Platten farbig umrandet. Darunter eine kurze Zeile (Temperatur, Last, RAM, LAN, Laufzeit) und je Volume ein Balken mit frei/gesamt und Prognose.

## 2026.12.64 – 11. Dezember 2026

- **NAS-Wächter** (Wachwerk): liest den QNAP-Server aus der QNAP-Integration – Zustand, Festplatten mit Zustand, Temperatur und Modell, Speicher je Volume mit Balken und Prognose „voll in ~… Tagen“ (aus dem täglichen Verlauf), System- und CPU-Temperatur, Last, Netzwerkanschlüsse, Laufzeit. Karte auf Wachwerk › Netzwerk, Zeile in der Haus-Technik.
- Meldungen (neue Art „NAS & Backups“): Platte defekt oder zu heiß, Volume ab 90 % voll bzw. voll in 30 Tagen, System zu heiß, NAS 10 Min. nicht erreichbar, Backup fehlgeschlagen. Hinweis bei Desktop-Platten (z. B. WD Green) und bei abgeschalteten Platten-Sensoren.
- **Backups von Home Assistant**: letztes, nächstes, Größe, Ziele; Hinweis mit Anleitung, wenn die Backups nur auf Home Assistant und nicht auf dem NAS liegen. Im Sicherheits-Check zusätzlich „Backup fehlgeschlagen“ und „Backups nur auf Home Assistant“.
- Der NAS wird auf der Netzwerk-Seite einmal als „wichtig“ markiert (30 Min. offline → Nachricht); wer es abwählt, bleibt dabei.
- Wochenbericht: Zeile je NAS (Platten, volle Volumes, Hinweise) und Backup-Hinweis.
- Behoben: Einstellungen › Wachwerk › Netzwerk öffnete die Einstellungen für Internet, WLAN & Strom. Heißt jetzt „Netzwerk & NAS“ mit Schalter „NAS & Backups“.

## 2026.12.63 – 11. Dezember 2026

- Wachwerk › Netzwerk liest jetzt die Geräteliste von FRITZ!Box Netzwerk (Sensor „Geräte“) statt nur der Gerätetracker: WLAN-Band, Repeater („über …“), Gastnetz, Verbindungsrate und Signalqualität sind damit für alle Geräte da.
- Gerätedetails zeigen zusätzlich Hersteller/Modell, Internetzugang (erlaubt/gesperrt) und „Erstmals gesehen“; gesperrte Geräte bekommen in der Liste die Marke „kein Internet“.
- Internet-Karte: aktueller Durchsatz, Leitungsrate und Online-Dauer direkt aus der FRITZ!Box.

## 2026.12.62 – 11. Dezember 2026

### Neu – Wachwerk › Netzwerk
Neue Unterseite von Wachwerk (neben Sicherheit). Datenquelle sind die Gerätetracker der Integration **FRITZ!Box Netzwerk** (bzw. FRITZ!Box Tools); Hauswerk liest nur und ändert nichts an der FritzBox.
- **Kopf:** wie viele Geräte online sind, WLAN/LAN, Gastnetz, neue Geräte; Filter Alle · Online · Offline · Neu · Gast · Wichtig · Falsches Netz.
- **Geräte** nach Heimnetz und Gastnetz: IP, WLAN-Band bzw. LAN, über welchen Repeater, zuletzt online, zugehöriges Home-Assistant-Gerät und ob dessen Entitäten erreichbar sind.
- **Neu im Netz:** Beim ersten Einlesen gelten alle Geräte als bekannt; danach kommt für jedes neue Gerät einmal eine Nachricht mit „Kenne ich“.
- **Internet:** Status, Durchsatz (falls die Integration ihn liefert), Ausfälle der letzten 30 Tage mit Dauer.
- **Je Gerät (antippen):** Details, Soll-Netz (Heimnetz, Smart-Home, Gastnetz) – steht es im falschen Netz, zeigt das die Seite und der Sicherheits-Check –, „Wichtig“ (Nachricht nach 30 Min. offline), Kenne ich / Vergessen.
- Einstellungen › Wachwerk › Netzwerk: Seite an/aus, neue Geräte melden an/aus.

## 2026.12.61 – 11. Dezember 2026

### Behoben – Sicherheits-Check aktualisierte sich nicht nach Änderungen
- Der Check lief nur einmal je Stunde. Jetzt alle 5 Minuten und sofort beim Öffnen des Fensters „Sicherheits-Check“ – Zwei-Faktor eingerichtet, Token gelöscht oder Backup gemacht sind damit gleich sichtbar.
- Kopf der Karte zeigt, wann zuletzt geprüft wurde.
- Karte einklappbar: Pfeil oben rechts klappt sie auf eine Zeile zusammen (mit Ampel und Zahl der Hinweise), antippen klappt wieder auf. Bleibt eingeklappt, bis ein neuer Hinweis dazukommt. Ist alles gut, ist sie von selbst eingeklappt.

## 2026.12.60 – 11. Dezember 2026

### Behoben
- Prüfung (hassfest): der Sicherheits-Check liest den Status von Nabu Casa – „cloud“ steht jetzt unter `after_dependencies` im Manifest. Inhaltlich wie 2026.12.59.

## 2026.12.59 – 11. Dezember 2026

### Neu – Wachwerk: Sicherheits-Check
Neue Karte unter Wachwerk › Sicherheit: wie gut Home Assistant von außen geschützt ist. Wachwerk prüft stündlich und ändert nichts selbst; antippen zeigt je Punkt, was zu tun ist.
- **Anmeldung:** Admins ohne Zwei-Faktor (rot), mehr als zwei Admins, Zugangstoken, die über ein Jahr nicht benutzt wurden.
- **Fernzugriff:** Nabu Casa aktiv (gut) bzw. Hinweis bei einer eigenen externen Adresse (offener Port?).
- **Cloud:** Integrationen über Hersteller-Clouds, mit lokaler Alternative (z. B. Tuya → LocalTuya, Bambu → LAN-Modus).
- **Updates:** offene Sicherheits-Updates, Home Assistant nicht aktuell, Firmware der Homematic-Zentrale.
- **Backup:** Alter des letzten Backups (gelb ab 7, rot ab 14 Tagen) bzw. kein Backup.
- **Checkliste zum Abhaken** für das, was Home Assistant nicht sieht: FritzBox-Portfreigaben, UPnP, Gastnetz für IoT-Geräte, CCU-Passwort und -Firewall, Fernwartung des Wand-Tablets, Zwei-Faktor bei Cloud-Konten, Passwort-Manager. Ein Haken gilt ein Jahr.
- Neue Hinweise stehen im Protokoll; im Wochenbericht eine Zeile „🔐 Sicherheit: …“, solange etwas offen ist.

## 2026.12.58 – 9. Dezember 2026

### Behoben – Druckwerk: „fertig um“ und Restzeit stimmten nicht
- Druckwerk rechnet das Ende jetzt aus der **Restzeit des Druckers**, gezählt ab ihrer letzten Meldung (statt aus dem nur minutengenauen, oft nachhinkenden Endzeit-Sensor). Ohne Restzeit gilt die Endzeit.
- **Probe mit dem Fortschritt:** Aus Startzeit, bisheriger Dauer und Prozent wird hochgerechnet. Meldet der Drucker „fertig“, obwohl der Fortschritt noch nicht bei 99 % ist, gilt die Hochrechnung; weicht die Restzeit stark davon ab (mehr als ein Drittel bzw. 15 Min.), wird gemittelt.
- Dieselbe Rechnung überall: Drucker-Seite (fertig um, Restzeit), Kopfzeile, Startkachel und Live-Kachel auf dem iPhone. Die Restzeit zählt in der Seite minutengenau herunter.

## 2026.12.57 – 8. Dezember 2026

### Neu – Klingel: Reaktionszeit messen
- Bei jedem Klingeln misst Wachwerk, wann das Klingeln in Home Assistant ankam, wann Hauswerk den Befehl gab und wann die Zentrale Licht bzw. Gong bestätigt hat. Im Protokoll unter „Klingel-Signal“, z. B. „erkannt 18:02:11 · Befehl +12 ms · Licht bestätigt +850 ms · Gong: keine Rückmeldung · Funk: CCU 26 %“.
- Klingel-Karte: letzte Reaktion und Median der letzten 20 Mal, wie oft das Licht ohne Bestätigung blieb bzw. länger als 3 s brauchte.
- Die Strecke Taster → Zentrale lässt sich nicht messen (der Taster sendet keinen Zeitstempel); ist sie langsam, zeigt das der Duty Cycle in derselben Zeile.

## 2026.12.56 – 8. Dezember 2026

### Geändert – Klingel-Einstellungen an einer Stelle
- Einstellungen › Wachwerk: statt „Alarmanlage, Klingel & Kamera“, „Klingel: Gong & Licht“ und „Klingel-Ruhezeit“ gibt es einen Punkt **Klingel** mit den Abschnitten Taster & Kamera, Gong, Licht und Leise (Gong aus bei Fokus bzw. Ruhezeit). „Alarmanlage“ ist ein eigener, kurzer Punkt.

## 2026.12.55 – 8. Dezember 2026

### Neu – Wachwerk: Klingel mit Gong und Licht (ersetzt eigene Klingel-Automation)
Unter Einstellungen › Wachwerk › „Klingel: Gong & Licht“:
- **Gong:** Sirene bzw. Klingelton-Gerät, z. B. HmIP-MP3P (`homematicip_local.play_sound` mit Klingelton, Lautstärke, Dauer; andere Sirenen über `siren.turn_on`).
- **Licht beim Klingeln:** eine Lampe kurz in Gelb, Rot, Grün, Blau, Lila oder Weiß – danach wieder genau wie vorher (z. B. Nachtlicht 10 % weiß bzw. aus). Klingelt es erneut, verlängert sich die Zeit; nach einem Neustart wird nichts gelb stehen gelassen.
- **Gong aus, wenn an:** z. B. Fokus des iPhones oder ein Helfer „Baby schläft“ – dann nur Licht und Nachricht; ebenso in der Klingel-Ruhezeit.
- **Funklage im Protokoll** bei jedem Klingeln: Duty Cycle der Homematic-Zentrale und Access-Points, Sperre des Gongs.
- Klingel-Karte zeigt „Gong & Licht“ bzw. „Gong aus – Fokus“.
- Klingel als Ereignis-Entität (`event.*`): auch der erste Druck nach einem Neustart zählt.

## 2026.12.54 – 8. Dezember 2026

### Behoben – Termine: laufender Termin als senkrechter Strich über der Seite
- Ein gerade laufender Termin (z. B. „Jule Außendienst“) wurde unter Termine als schmaler Strich am linken Rand mit senkrechtem Text über alle Karten gezeichnet, die Karte „Heute“ blieb leer. Grund: Die Jetzt-Markierung der Tagesbalken (Heizwerk) galt für alles mit der Klasse „now“ – auch für die Terminzeile. Sie gilt jetzt nur noch in den Balken.
- Termine über mehrere Tage zeigen statt der Uhrzeit von gestern „seit Mo · bis Mi“ bzw. „seit Mo · bis 18:00“.

## 2026.12.53 – 8. Dezember 2026

### Behoben – „Notifications Rate Limited“: zu viele Pushes durch Live-Kacheln
Die Home-Assistant-App erlaubt 500 Pushes je Tag (bis Mitternacht UTC, bei uns 1 Uhr); danach kommt bis dahin nichts mehr an. Jedes Update einer Live-Kachel ist ein Push – und die Kachel des 3D-Druckers wurde bei jeder neuen Schicht und jedem Prozent neu gesendet, die von Waschmaschine & Co. bei jeder Minute, um die sich „fertig ≈“ verschob.
- Live-Kacheln werden jetzt höchstens alle paar Minuten aktualisiert: 3D-Drucker und Saugroboter alle 5, Waschmaschine & Co. alle 10, Mähroboter alle 10, Lüften und Bewässerung alle 2 Minuten. Sofort geht nur ein echter Wechsel (z. B. Druck vom Drucker angehalten, Fehler, Lüften „Fenster schließen“, neue Zone). Das Herunterzählen bis „fertig“ macht das iPhone selbst.
- Tagesbudget: Hat eine App an einem Tag schon 350 Pushes bekommen, aktualisiert Hauswerk ihre Live-Kacheln nicht mehr (Eintrag im Protokoll). Nachrichten wie „fertig“ oder Warnungen kommen weiter.
- Live-Kachel „3D-Drucker“ ist jetzt auch ohne eigene Auswahl je Empfänger dabei.

## 2026.12.52 – 7. Dezember 2026

### Behoben – Live-Kacheln ließen sich nicht speichern
- Seit Druckwerk (2026.12.51) gibt es die Live-Kachel „3D-Drucker“. Wer sie unter Benachrichtigungen › Live-Kacheln einschaltete, bekam „Ungültiger Wert bei live_map …“, weil die neue Art beim Speichern noch nicht erlaubt war. Jetzt lässt sie sich je Empfänger speichern.
- Die Zählung je Empfänger stimmt wieder („6 von 6“ statt „6 von 5“).

## 2026.12.51 – 7. Dezember 2026

### Neu – Druckwerk: Seite für den 3D-Drucker
Neues Modul für Drucker von Bambu Lab (Integration „Bambu Lab“ aus HACS) mit Steckdose. Beim ersten Start ist der Drucker schon gewählt; Steckdose und Ausschalten unter Einstellungen › Druckwerk.
- **Drucker:** Fortschrittsring, Aufgabe, Schicht 12/15, fertig um, Restzeit, Gewicht, Strom und Kosten bisher; Düse, Bett und Druckraum mit Ziel; Titelbild bzw. Kamera; Druckraumlicht und Steckdose an/aus. Pause und Abbrechen erscheinen nur, wenn die Integration Knöpfe dafür hat – bei Bambu-Cloud mit Autorisierung nicht.
- **Filament:** AMS mit Farbe, Typ und Restmenge je Slot, „in Benutzung“, Feuchte-Ampel mit Grenze, Trocknung mit Restzeit, externe Spule.
- **Verlauf:** jeder Druck (auch aus der Bambu-App) mit Dauer, Gewicht, kWh und Kosten – Strom aus der Leistung der Steckdose aufsummiert, Preis aus dem Energie-Dashboard, Filament je kg einstellbar (Standard 20 €). 30-Tage-Übersicht mit Erfolgsquote und Bereitschaftsverbrauch.
- **Wartung nach Druckstunden:** Druckplatte (50 Std.), Führungsstangen (200), Düse/Hotend (300), Lüfter/Filter (400), Riemen (500) – Intervalle änderbar, „Erledigt“ in der Nachricht oder auf der Seite.
- **Steckdose nach dem Druck aus** (auf Wunsch): sobald Düse und Bett unter 40 °C sind und 10 Min. vergangen sind – nie während Druck, Pause oder AMS-Trocknung.
- **Nachrichten:** „fertig“ mit Titelbild, Dauer, Gewicht, kWh und €; Fehler (HMS, Druckfehler), abgebrochen oder vom Drucker angehalten (z. B. Filament leer) als wichtig; AMS eine Stunde zu feucht, Filament fast leer, Wartung fällig. Live-Kachel auf dem iPhone während des Drucks.
- Startseite: Kachel „Druckwerk · 64 % · fertig 23:40“; Wochenbericht mit Drucken, Stunden, kWh und Kosten.
- Viele Module: Die Modul-Leiste oben scrollt jetzt zum aktiven Modul.

## 2026.12.50 – 7. Dezember 2026

### Geändert – Bildschirmschoner: Warnung nur mit Überschrift
- Seit die amtlichen Warnungen wieder ihren Text haben (2026.12.48), stand im Bildschirmschoner die ganze Beschreibung samt Empfehlung. Jetzt zeigt er nur die Überschrift, z. B. „Amtliche WARNUNG vor MARKANTER GLÄTTE“. Den vollen Text gibt es nach dem Aufwecken unter Wachwerk › Wetter & Warnungen.
- Kurze Zusätze bleiben, z. B. „Trockner fertig · 1:31 Std. · 0,70 kWh – ausräumen“.

## 2026.12.49 – 7. Dezember 2026

### Behoben – Nachricht kam doppelt aufs iPhone
- Ist dieselbe Home-Assistant-App zweimal als Empfänger eingetragen – einmal als Dienst (`mobile_app_…`) und einmal als Entität (`notify.…`, seit Home Assistant 2025) –, kam jede Nachricht zweimal, z. B. „Waschmaschine fertig“. Seit 2026.12.11 schickt Hauswerk beide über denselben App-Dienst, also zweimal an dasselbe Handy.
- Jetzt geht jede Nachricht je App nur einmal raus, egal über welchen Eintrag sie gewählt ist.

### Behoben – „1:26 Std,, 0,27 kWh“
- In der Fertigmeldung wurde auch der Punkt von „Std.“ zum Komma. Jetzt: „1:26 Std., 0,27 kWh“. Dasselbe Muster in „Lüften nicht gelernt“ (Protokoll) und im Jahresrückblick (Mähen) ist ebenfalls behoben.

## 2026.12.48 – 7. Dezember 2026

### Behoben – amtliche Warnung ohne Inhalt
- Seit Home Assistant 2026.11 liefert die NINA-Integration Überschrift, Text und Empfehlungen nicht mehr als Attribute am Warnungs-Sensor. Wachwerk zeigte deshalb nur „Amtliche Warnung“ mit dem Namen des Sensors – in der Nachricht, unter Wetter & Warnungen und unter der Glocke.
- Jetzt holt Wachwerk je Warnung einmal die Einzelheiten über die neue NINA-Aktion „Details abrufen“: Überschrift, Text und „Empfehlung: …“. Klappt das nicht, stehen Überschrift, Absender und Stufe aus den neuen NINA-Sensoren da.
- Auch der DWD-Sensor („Aktuelle Warnstufe“) zeigt jetzt Überschrift, Text und Handlungsempfehlung statt „Amtliche Warnung“; mehrere Warnungen als „… (+1)“.

## 2026.12.47 – 7. Dezember 2026

### Behoben – Modul-Logo in der Nachricht auf dem iPhone
- Statt des Logos zeigte die Mitteilung ein kleines Bild mit „Fehler beim Laden …“: Die Home-Assistant-App konnte das Logo über den relativen Pfad nicht laden.
- Jetzt bekommt die App die vollständige Adresse über den Zugang von außen (z. B. Nabu Casa) – das klappt zu Hause und unterwegs. Ohne Zugang von außen bleibt es beim relativen Pfad. Gilt ebenso fürs Logo auf Android.
- Das Logo von **Putzwerk** fehlte ganz (Nachrichten von Putzwerk hätten denselben Fehler gezeigt) und ist ergänzt; ein Test prüft jetzt, dass jedes Modul sein Logo hat.

## 2026.12.46 – 7. Dezember 2026

### Behoben – weitere Seiten zeigten neue Werte verspätet
Nach dem Fehler bei Lüften (2026.12.45) ist der ganze Weg „Gerät ändert sich → Panel zeigt es“ geprüft:
- **Seiten:** Sofort nachgezogen werden jetzt auch die Raumseite (Heizwerk › Raum), Beetwerk › Garten, Wartung und Termine – bisher erst beim nächsten Neuaufbau aus anderem Grund.
- **Fenster, die nur anzeigen:** Raum › Lüften, Update, Gerät der Geräte-Gesundheit und Bewässerungszone folgen neuen Werten, während sie offen sind (nur wenn sich ihr Inhalt wirklich ändert; Fenster mit Eingaben bleiben unberührt).
- **Sofort statt im Minutentakt:** Wachwerk (Tür auf/zu, Melder, Klingel), Wartung (Aufgabe erledigt, auch über den Knopf in der Nachricht), Beetwerk (Mäher fährt los/heim, Ventil auf/zu) und Putzwerk schicken ihren neuen Stand jetzt nach einer Sekunde ans Panel. Bisher kam er erst mit der nächsten Minute. Mehrere Änderungen in derselben Sekunde ergeben eine Meldung.

## 2026.12.45 – 7. Dezember 2026

### Behoben – Heizwerk › Lüften aktualisierte sich nicht sofort
- Nach dem Schließen eines Fensters blieb z. B. „Genug gelüftet – Fenster schließen“ stehen, bis die Seite aus einem anderen Grund neu aufgebaut wurde. Heizwerk meldete den neuen Stand zwar nach einer Sekunde, die Seite Lüften (ebenso Therme) übernahm ihn aber nicht.
- Jetzt zeigen Lüften und Therme jede Meldung von Heizwerk sofort – Fenster zu, Lüft-Timer, Feuchte, Anlagenwerte.

## 2026.12.44 – 6. Dezember 2026

### Neu – Wachwerk meldet, wenn ein Homematic-Access-Point ausfällt
- Homematic-Access-Points (HmIP-HAP, HmIP-DRAP) werden automatisch erkannt. Meldet sich einer 10 Minuten nicht, kommt „HmIP_Router offline“ mit Raum und Hinweis: Geräte in seiner Nähe funken dann nur noch direkt mit der CCU – schwacher Empfang, mehr Funk-Auslastung. Anlass: Benachrichtigungen › Wachwerk › Internet & WLAN, mit Knopf „Gesehen“.
- Ist er wieder da, steht „… wieder da – war 14 Std. weg“ im Protokoll und in der Zeitleiste „Heute“, die Nachricht verschwindet.
- **Wachwerk › Haus-Technik** zeigt die Access Points mit Raum und Zustand; ein ausgefallener zählt als auffällig.
- Abschaltbar unter Wachwerk › Einstellungen › Internet, WLAN & Strom › Homematic-Access-Points.

## 2026.12.43 – 6. Dezember 2026

### Geändert – Funk: der bessere Wert zählt
- Homematic meldet den Empfang in zwei Richtungen (RSSI Gerät und RSSI Gegenstelle). Steht ein Access Point (z. B. HmIP-HAP) in der Nähe, ist eine davon gut, die andere bleibt der direkte Empfang der weiter entfernten CCU. Bisher zählte der schlechtere Wert – Geräte galten als „Funk schwach“, obwohl sie über den Access Point gut erreichbar sind.
- Jetzt zählt überall der bessere Wert: Wartung › Geräte-Gesundheit (Funk schwach, Funk je Raum), Lichtwerk und Rollwerk.

## 2026.12.42 – 6. Dezember 2026

### Neu – Update-Übersicht (Wartung › Updates)
- **Alle wartenden Updates an einer Stelle:** Home Assistant (Core, Betriebssystem, Supervisor), Add-ons, HACS-Integrationen und -Karten, Blueprints sowie Firmware von Geräten und Integrationen – aus den Update-Entitäten von Home Assistant.
- **Wichtige zuerst:** Home Assistant selbst und Updates mit Sicherheitskorrektur (laut Beschreibung) stehen oben, mit „wichtig“ bzw. „Sicherheit“.
- **Hinweis auf Breaking Changes:** bei einer neuen Monatsversion von Home Assistant, einem großen Versionssprung (z. B. v1 → v2) oder wenn Beschreibung bzw. Release-Notes „Breaking“ erwähnen.
- **Update antippen:** Versionen, Kurzbeschreibung und die Release-Notes direkt aus Home Assistant, dazu der Link zur Seite der Release-Notes.
- **Installieren nur auf Tipp** (Administratoren): mit Rückfrage, und wo das Update es anbietet (Home Assistant, Add-ons) vorher mit Backup – abschaltbar. **Überspringen** blendet eine Version aus; „übersprungen“ holt sie zurück.
- **Glocke und Wochenbericht:** „3 Updates warten“ unter der Glocke, im Wochenbericht eine Zeile „🔄 Updates“.
- **Nachricht:** einmal am Tag ab 18 Uhr (einstellbar), nur wenn neue Versionen dazugekommen sind – mit „Ansehen“ und „Gesehen“. Standard: nur Protokoll; unter Benachrichtigungen › Hauswerk › Updates warten aufs Handy stellbar.
- Einstellungen unter Wartung › Updates › Einstellen bzw. Einstellungen › Haus › Updates.

## 2026.12.41 – 6. Dezember 2026

### Behoben – „nicht erreichbar“ nach jedem Neustart
- „Leuchte nicht erreichbar“ (und ebenso Rollladen bzw. Thermostat) kam nach jedem Neustart von Home Assistant erneut, wenn das Gerät weiter offline war. Hauswerk vergaß beim Neustart, dass es schon gemeldet hatte.
- Jetzt übersteht die Wiederholsperre den Neustart: Dieselbe Meldung kommt erst wieder, wenn sich das Gerät zwischendurch gemeldet hat – oder frühestens nach 12 Stunden. Beim Thermostat zählt kurz nach dem Start nicht mehr als „wieder da“.
- **Neuer Knopf „Gesehen“** in diesen Nachrichten: Danach ist Ruhe, bis das Gerät wieder erreichbar war – auch über Neustarts hinweg.

## 2026.12.40 – 6. Dezember 2026

### Intern – Aufräumen, Schritt 3
- **Hausmodi auch im Backend entfernt:** Seit 2026.12.25 waren sie im Panel nicht mehr zu sehen. Jetzt sind auch der Befehl `hauswerk/haus/mode`, die Einstellungen „Hausmodi“ und „Hausmodi auf der Startseite“, die Liste der Modus-Aktionen und der zuletzt ausgeführte Modus weg. Alte gespeicherte Werte werden beim Start verworfen.
- Ungenutzte Importe, Konstanten und Variablen entfernt, u. a. in Lichtwerk, Rollwerk, Heizwerk, Kraftwerk, Dienste und Protokoll.
- README und Panel-Vorschau ohne Hausmodi.
- Für dich ändert sich nichts.

## 2026.12.39 – 6. Dezember 2026

### Intern
- Aufräumen, Schritt 2: gemeinsame Helfer in `geraet.py` – Gerät und Raum einer Entität, Leistung (W/kW/mW) und Leistung am Gerät, Batterie am Gerät, Langzeitstatistik aus dem Recorder.
- Lichtwerk, Wachwerk, Rollwerk, Kraftwerk, Heizwerk, Beetwerk, Dienste, Jahresrückblick und Battery Notes nutzen diese Helfer statt eigener Kopien; nicht mehr benötigte Importe entfernt.
- Kleine Vereinheitlichungen: Leistung in mW wird überall umgerechnet; der Wachwerk-Melder zeigt den Ladestand von Battery Notes, wenn vorhanden.

## 2026.12.38 – 6. Dezember 2026

### Intern – altes Layout vollständig entfernt
- Heizwerk, Rollwerk, Lichtwerk, Kraftwerk und Wartung haben keinen Code des früheren Layouts mehr, damit ist das Aufräumen abgeschlossen. Entfernt sind die Seiten-Varianten, die Wand-Kacheln des alten Tabletmodus, die alten Kopfkacheln und rund 650 nicht mehr genutzte CSS-Regeln.
- Das Panel hat rund 1 500 Zeilen weniger und ist komprimiert etwa 7 % kleiner (433 statt 465 KB). Es lädt etwas schneller, vor allem auf dem Tablet.
- Für dich ändert sich nichts: Alle Seiten sehen gleich aus, das ist per Bildvergleich geprüft.

### Geändert
- **Lichtwerk › Einstellungen › Räume im Haus anordnen:** Die Reihenfolge der Stockwerke und Räume lässt sich wieder einstellen. Bisher ging das nur über das Haus-Bild des alten Tablet-Layouts.

## 2026.12.37 – 6. Dezember 2026

### Geändert – Batterie: Ladestand von Battery Notes zählt wieder
- **„Batterie schwach“** gilt weiter nur für Geräte in Battery Notes. Ausgelöst wird es jetzt durch „Batterie fast leer“ von dort **oder** durch den Ladestand von Battery Notes (Battery+) bis zur Grenze in Hauswerk (Standard 20 %, einstellbar unter Benachrichtigungen › Batterie schwach).
- Angezeigt wird überall der Ladestand von Battery Notes, und die Batterie-Prognose rechnet mit ihm: Wartung, Geräte-Gesundheit, Heizwerk, Lichtwerk.

## 2026.12.36 – 6. Dezember 2026

### Geändert – Batterie-Meldungen nur noch von Battery Notes
- **„Batterie schwach“ meldet Hauswerk nur noch, wenn Battery Notes „Batterie fast leer“ sagt** – mit der Grenze, die in Battery Notes je Gerät eingestellt ist. Hauswerks eigene Prozent-Grenze zählt dafür nicht mehr. Das gilt überall:
  - Wartung (Aufgabe „Batterie wechseln“),
  - Geräte-Gesundheit,
  - Heizwerk-Nachricht „Batterie schwach“,
  - Lichtwerk.
- Geräte ohne Battery Notes melden keine schwache Batterie mehr. Ihr Ladestand steht weiter unter „Alle Batterien“, und die Prognose rechnet weiter mit ihm.
- **Wechsel landet in Battery Notes:** „Gewechselt“ bzw. „Erledigt“ in der Wartung trägt den Wechsel dort ein, über den Knopf „Batterie ersetzt“ des Geräts bzw. die Aktion `battery_notes.set_battery_replaced`. Im Verlauf steht „Batterie gewechselt · in Battery Notes eingetragen“.
- Die Heizwerk-Nachricht „Batterie schwach“ hat dafür den Knopf **„Gewechselt“**. Sie kommt einmal je Gerät statt je Batterie-Sensor und nennt den Batterie-Typ.

## 2026.12.35 – 6. Dezember 2026

### Geändert – Putzwerk › Grundriss ohne Lücken
- Die Räume füllen den Plan jetzt vollständig. Jeder Raum wächst gleichmäßig in die freien Flächen bis an seinen Nachbarn bzw. den Rand. Zwischen den Räumen bleibt nur eine feine Fuge, keine leeren Flächen mehr.
- Die Lage der Räume zueinander bleibt erhalten, z. B. Wohnzimmer links unten, Küche Anbau rechts.

## 2026.12.34 – 6. Dezember 2026

### Behoben – Putzwerk › Grundriss erschien nicht
- Statt des Grundrisses kam weiter das Kartenbild des Roboters. Die Kartenbilder mit Raumangaben (z. B. „Robiboter EG_custom“) stammen aus einer eigenen Integration und hängen nicht am Gerät des Roboters, deshalb hat Putzwerk sie nicht gefunden.
- Jetzt sucht Putzwerk alle Kartenbilder mit Raumangaben ab, zuerst das zum Kartenbild passende (`…_custom`).

## 2026.12.33 – 6. Dezember 2026

### Geändert – Putzwerk › Räume am Handy
- **Grundriss gleich oben:** Am Handy steht der Grundriss jetzt in der Karte „Räume“ direkt über den Kacheln, statt ganz unten als eigene Karte. Ampel, Fortschritt und Antippen funktionieren wie am Tablet. „Kartenbild“ unter dem Plan öffnet das Bild des Roboters.
- Tablet und PC bleiben unverändert: links die Kacheln, rechts der Grundriss.

## 2026.12.32 – 6. Dezember 2026

### Geändert – Putzwerk › Räume
- **Grundriss statt Kartenbild:** Die Karte rechts (am Handy unter den Räumen) zeigt jetzt den Grundriss – mit Ampel, Fortschritt beim Saugen und Antippen zum Auswählen. Das Kartenbild des Roboters öffnet „Kartenbild“ oben in der Karte.
- **Die Raum-Kacheln bleiben** wie vor 2026.12.31. Plan und Kacheln teilen sich die Auswahl: Ein Raum, den du im Plan antippst, ist auch in den Kacheln gewählt. Der Umschalter „Kacheln/Grundriss“ entfällt.

## 2026.12.31 – 6. Dezember 2026

### Neu – Putzwerk › Räume als Grundriss
- Statt Kacheln zeigt Putzwerk die Räume jetzt als **Grundriss** – so, wie sie auf der Karte des Roboters liegen. Die Lage kommt aus dem Kartenbild mit Raumangaben (z. B. „Robiboter EG_custom“). Überschneidungen der Raum-Rechtecke teilt Putzwerk in der Mitte, damit ein sauberer Plan entsteht.
- **Ampel:** Jeder Raum ist grün (sauber), orange (fällig) oder rot (überfällig) und zeigt, wann er zuletzt dran war.
- **Beim Saugen:** Gereinigte Räume füllen sich türkis, der aktuelle Raum pulsiert, und die noch geplanten stehen grau mit „kommt noch“ da.
- **Antippen wählt:** Ein angetippter Raum bekommt einen violetten Rahmen und ein Häkchen. Danach wie gewohnt 1×, 2× oder 3× wählen und „Reinigen“ tippen.
- **„Kacheln“** schaltet je Gerät zurück auf die bisherige Ansicht, „Grundriss“ wieder hin. Karten ohne Raumangaben zeigen weiter Kacheln.

## 2026.12.30 – 6. Dezember 2026

### Neu – Geräte-Gesundheit: Geräte nicht bewerten
- Im Fenster eines Geräts (Wartung › Geräte-Gesundheit › Gerät antippen) blendet **„Nicht bewerten“** ein Gerät aus. Gedacht ist das z. B. für ein Gerät, das absichtlich oft aus ist, oder einen Sensor, dessen Funkwert nichts bedeutet.
- Ein ausgeblendetes Gerät zählt nicht mehr als offline, Batterie schwach oder Funk schwach. Es fehlt auch in Batterie-Prognose, Einkaufsliste und Funk je Raum.
- **„2 nicht bewertet“** unten in der Karte listet alle ausgeblendeten Geräte; „Wieder bewerten“ holt eines zurück. Ändern dürfen das nur Administratoren.

## 2026.12.29 – 6. Dezember 2026

### Neu – Jahresrückblick über alle Module
- **Ein Fenster mit allem, was das Jahr ausmacht** – unter Einstellungen › Haus › Jahresrückblick, im Wochenbericht und in Kraftwerk › Bericht › Jahr („Rückblick über alle Module“):
  - **Heizen:** Wärme und Kosten, wetterbereinigt gegen das Vorjahr (Verbrauch je Gradtag). Dazu, ob das Jahr milder oder kälter war und was das ausmacht, z. B. „wetterbereinigt 8 % sparsamer – gespart ca. 96 €“.
  - **Solar:** Ertrag, wie viel selbst genutzt, wie viel autark und der Vorteil in Euro, verglichen mit dem Vorjahr.
  - **Strom aus dem Netz** mit Kosten und die **größten Verbraucher** aus dem Energie-Dashboard mit kWh und Euro.
  - **Aufgefallen:** Hinweise des Kraftwerk-Wächters (Stromfresser, Grundlast) und was „Standby nachts aus“ spart.
  - **Mähen** (Betriebsstunden), **Saugen** (Fahrten, Fläche, Stunden) und **Wartung** (erledigte Aufgaben, Kosten).
- **Zeitraum:** im laufenden Jahr vom 1. Januar bis heute, verglichen mit demselben Zeitraum im Vorjahr. Die beiden Jahre davor lassen sich ebenfalls wählen.
- **Einmal im Jahr als Nachricht:** am 1. Januar um 10 Uhr der Rückblick aufs vergangene Jahr, über die Kanäle des Wochenberichts (abschaltbar). „Senden“ im Fenster schickt ihn sofort.

## 2026.12.28 – 6. Dezember 2026

### Neu – Kraftwerk steuert
Unter Einstellungen › Kraftwerk › Steuern gibt es drei neue Funktionen. Was gerade läuft, zeigt Kraftwerk › Geräte in der Karte „Steuern“.
- **Überschuss nutzen:** Kraftwerk schaltet Geräte ein, wenn Sonnenstrom übrig ist. Bis zu 10 Regeln, jeweils mit Grenze in W, Zeitfenster und Wartezeit gegen kurze Sonnenlücken.
  - *Einmal starten* (z. B. Spülmaschine oder Trockner mit „Start später“ bzw. Fernstart): drückt den Knopf bzw. schaltet einmal am Tag ein, sobald genug übrig ist. Auf Wunsch startet das Gerät spätestens zu einer Uhrzeit, auch ohne Überschuss.
  - *Laufen lassen* (z. B. Heizstab, Pool-Pumpe, Steckdose): an bei Überschuss. Aus, sobald das Haus 5 Min. lang aus Netz bzw. Akku zieht, frühestens nach der Mindestlaufzeit.
  - **Akku zuerst:** Die Ladeleistung des Akkus zählt erst ab dem gewählten Ladestand als Überschuss.
  - **Von Hand hat Vorrang:** Schaltest du ein Gerät, das Kraftwerk eingeschaltet hat, von Hand aus, bleibt es heute aus.
- **Standby nachts aus:** Gewählte Steckdosen (Fernseher, Konsole, PC …) gehen zur Uhrzeit aus und morgens wieder an.
  - Ausgeschaltet wird nur, was gerade kaum Strom zieht; ein laufender Fernseher bleibt an.
  - Morgens geht nur wieder an, was Kraftwerk ausgeschaltet hat; das gilt auch nach einem Neustart.
  - Dazu die gemessene Einsparung in kWh im Jahr.
- **Akku schützen:** Abends liest Kraftwerk die Solar-Prognose für morgen; sie wird automatisch gefunden, z. B. bei Forecast.Solar.
  - Bei einem trüben Tag setzt es die Entlade-Reserve des Speichers hoch und meldet das. Ist die Prognose wieder gut, geht die Reserve zurück auf normal.
  - Ohne Reserve-Entität kommt nur der Hinweis.
- Alle Schaltungen stehen im Protokoll (Filter Kraftwerk).

## 2026.12.27 – 6. Dezember 2026

### Geräte-Gesundheit
- **Batterie-Prognose:** Aus dem Verlauf der letzten 120 Tage (seit dem letzten Batteriewechsel) rechnet Hauswerk, wann eine Batterie die Grenze erreicht. Geräte, die in den nächsten 60 Tagen leer werden, stehen als „bald fällig“ in der Liste – z. B. „in ca. 3 Wochen“.
- **Batterien kaufen:** Neues Fenster mit der Einkaufsliste der nötigen Batterietypen (z. B. „2× AA, 1× CR2032“) und allem, was im Haus verbaut ist. Der Typ kommt aus der Integration Battery Notes.
- **Funk je Raum:** Neues Fenster mit der Empfangsstärke je Raum (Homematic, Zigbee …), schwächste Räume zuerst, aufklappbar bis zum einzelnen Gerät.

## 2026.12.26 – 2026-12-06

### Geändert – Startseite › Beetwerk
- In der Winterpause steht auf der Beetwerk-Kachel nur noch **„Winter ❄️“**, in Eisblau und ohne Akku.

## 2026.12.25 – 2026-12-06

### Entfernt – Hausmodi
- Die Hausmodi „Gute Nacht“, „Guten Morgen“, „Wir gehen“ und „Wir sind da“ sind aus Hauswerk entfernt: keine Zeile mehr unter Einstellungen › Haus, kein Fenster zum Einstellen und keine Knöpfe auf der Startseite bzw. am Tablet.
- Anwesenheit, Urlaub, Gäste, Party und Eco bleiben wie gewohnt unter Anwesenheit.

## 2026.12.24 – 2026-12-05

### Behoben – Tablet: „Einstellungen“ unten in der Leiste abgeschnitten
- Mit Putzwerk stehen links neun Einträge. Auf niedrigeren Bildschirmen (bzw. mit Zoom in Fully) reichte der Platz nicht, und „Einstellungen“ rutschte unten aus dem Bild.
- Jetzt werden die Einträge bei wenig Höhe kleiner (bis 900 px Höhe: kleinere Symbole und Schrift, weniger Abstand; unter 700 px nur noch die Logos). Reicht es trotzdem nicht, lässt sich die Leiste scrollen. „Einstellungen“ ist immer erreichbar.

## 2026.12.23 – 2026-12-05

### Intern – altes Layout entfernen, Schritt 2
- Die früheren Seiten von **Wachwerk** und **Beetwerk** (Karten-Raster und Wand-Kacheln des alten Tablet-Layouts) sind entfernt – rund 150 Zeilen. Beide Seiten gibt es seit 2026.12.6 nur noch im neuen Design; die Details des Mähers und der Bewässerung öffnen wie gewohnt im Fenster. Für dich ändert sich nichts.

## 2026.12.22 – 2026-12-05

### Geändert – Tablet geprüft
- Wachwerk, Lüften (Lüftdauer je Raum), Benachrichtigungen und Garage im Tablet-Layout durchgesehen – alles passt, Wachwerk scrollt bei vielen Karten.
- **Geräte-Auswahl:** Abdeckungen heißen nach ihrer Art – „Garage“ (z. B. die Saugroboter-Garage), „Tor“, „Markise“, „Jalousie“, „Rollo“ statt immer „Rollladen“.

### Intern – altes Layout entfernen, Schritt 1
- Der Code der früheren Widget-Startseite (Widgets, Anpassen, Ziehen, Wand-Startseite des alten Layouts) ist entfernt – rund 1 200 Zeilen. Seit 2026.12.7 war er nicht mehr erreichbar. Das Panel ist dadurch etwa 20 KB kleiner und lädt etwas schneller. Für dich ändert sich nichts.

## 2026.12.21 – 2026-12-05

### Neu – Putzwerk › Garage im Protokoll, auch von außen
- Bewegt jemand anderes das Tor, steht das jetzt im Protokoll (Filter Putzwerk) und unter Putzwerk › Verlauf › Zuletzt – mit Auslöser:
  - „Saugroboter Garage geöffnet – nicht von Putzwerk · von außen – Aqara-App, Taster oder das Gerät selbst“
  - „… durch Automation „Tor zu abends““ (bzw. Skript)
  - „… von Hand in Home Assistant (Jens)“
- Befehle von Putzwerk stehen wie bisher mit Grund da („öffnet – vor dem Start“) und nicht doppelt.

### Behoben
- **Heizwerk › Lüften › Lüftdauer je Raum:** „gelernt · 0 Lüftungen“, wenn die Anzahl noch nicht bekannt war – jetzt „gelernt“.

## 2026.12.20 – 2026-12-05

### Behoben – Wachwerk › Türen & Tore
- **„Niemand zu Hause – noch …“ stand da, obwohl jemand zu Hause war:** Die Liste der offenen Fenster und eingeschalteten Lichter wurde immer mitgeschickt. Jetzt erscheint der Hinweis nur, wenn laut Anwesenheit wirklich niemand zu Hause ist. Die Nachricht beim Verlassen war davon nicht betroffen.

## 2026.12.19 – 2026-12-05

### Geändert – Wachwerk übersichtlicher
- **Wetter & Draußen in einer Karte:** amtliche Warnungen, Unwetterschutz, Frost in der Nacht, UV & Hitze und Pollenflug stehen zusammen (bisher drei Karten). Antippen öffnet wie bisher die Einzelheiten – Warnung mit vollem Text, Frost & UV, Pollen.
- **„Beim Gehen noch offen“ entfällt als eigene Karte:** Ist niemand zu Hause und noch etwas offen oder an, steht der Hinweis in Türen & Tore, z. B. „Niemand zu Hause – noch Küche Tür offen“.
- **Wichtiges nach oben:** Karten mit Auffälligem (Warnung, Problem in der Haus-Technik, Melder löst aus oder ist stumm, Tür offen, Person im Garten) stehen oben.
- **Ruhiges eingeklappt:** Ist alles in Ordnung, schrumpfen Melder („7 ruhig · 2 trocken“), Türen & Tore („alle zu“) und Haus-Technik („alles läuft“) auf eine Zeile – antippen klappt auf.
- **Kopf ohne Doppelungen:** „Warnung lesen“, „Unwetterschutz aktiv“ und „geklingelt vor …“ stehen nur noch in ihren Karten.
- **Heute** zeigt die letzten 5 Ereignisse, „alle zeigen“ den Rest.
- Aus 11 Karten werden höchstens 8, bei ruhiger Lage deutlich weniger Höhe.

## 2026.12.18 – 2026-12-05

### Behoben – Putzwerk › Garage schloss nach der Rückkehr zu spät
- Nach der Rückkehr wartete Putzwerk nicht nur die eingestellte Zeit ab der Ankunft ab, sondern zusätzlich mindestens 145 s ab dem Öffnen des Tors. Diese Sperre ist für den Start gedacht, damit der Roboter Zeit zum Losfahren hat. Kam er nach dem Öffnen schnell an, schloss das Tor deshalb spürbar später.
- Jetzt gilt nach der Rückkehr nur „Tor schließt nach“ ab der Ankunft in der Station (Standard 60 s, einstellbar ab 15 s). Dazu kommt die Fahrzeit des Tors. Beim Start bleibt die Sperre.

## 2026.12.17 – 2026-12-05

### Geändert – Putzwerk › Einstellungen › Garage
- **Aufgeräumt, ohne Doppelungen:**
  - Sichtbar sind nur noch die Garage, „Automatisch öffnen und schließen“ und **eine** Zeit „Tor schließt nach“.
  - Diese Zeit gilt für beides: nach dem Ausfahren und nach der Rückkehr in die Station. Die getrennte Zeit „Nach dem Ausfahren schließen nach“ entfällt (mindestens 15 s).
- **Feinheiten mit „Experte“** (Knopf im Fenster, gilt auch für die Liste der Putzwerk-Einstellungen): Während der Fahrt schließen, Station ohne Strom, Start aus der App abfangen und „Öffnen dauert höchstens“. Die Werte bleiben gespeichert, auch wenn sie ausgeblendet sind.
- Die Zeile „Garage“ in der Liste ist kürzer: „Saugroboter Garage · automatisch · schließt nach 60 s“.
- **Rollwerk:** Die Garage des Saugroboters wird nicht mehr als Rollladen zum Hinzufügen angeboten.

## 2026.12.16 – 2026-12-05

### Geändert – Heizwerk › Lüften
- **Lüftdauer je Raum direkt auf der Seite Lüften:** neue Karte unter den Räumen mit Dauer und Lernstand je Raum – „gelernt · 5 Lüftungen“ (grün), „lernt · 1 von 3“ mit Fortschrittsbalken (türkis) oder „Richtwert · ohne Feuchtesensor“. Zählte die letzte Lüftung nicht, steht der Grund darunter. Antippen öffnet den Raum.

## 2026.12.15 – 2026-12-05

### Geändert – Heizwerk › Lüften: Lernen sichtbar und zuverlässiger
- **Lernstand am Raum:** Heizwerk › Lüften › Raum antippen zeigt unter den Werten die Lüftdauer und woher sie kommt:
  - „Richtwert nach Außentemperatur – lernt: 1 von 3 Lüftungen“,
  - „gelernte Lüftdauer · aus 5 Lüftungen“,
  - ohne Feuchtesensor „Richtwert (ohne Feuchtesensor lernt der Raum nicht)“.
  - Konnte die letzte Lüftung nicht ausgewertet werden, steht der Grund dabei, z. B. „Feuchte kaum gesunken“ oder „draußen kaum trockener“.
- **Protokoll:** „Lüften gelernt · 2 von 3 Messungen“ bzw. „… – gelernte Dauer gilt“; neu „Lüften nicht gelernt“ mit Grund.
- **Zuverlässiger lernen:** Feuchtesensoren melden träge, und nach dem Lüften steigt die Feuchte oft schon wieder, bevor das Fenster zu ist. Bisher zählte nur der Wert beim Schließen – viele Lüftungen ergaben dann „Feuchte kaum gesunken“ und wurden nicht gelernt. Jetzt zählt die niedrigste Feuchte während der Lüftung und der Zeitpunkt, zu dem sie erreicht war.

## 2026.12.14 – 2026-12-05

### Behoben – Live-Kachel nach „fertig“
- **Kein neuer Timer mehr, wenn die Waschmaschine fertig ist:** Nach dem Beenden der Kachel konnte auf dem iPhone noch ein letztes Update ankommen (Pushes überholen sich). Das iPhone startete die Kachel dann neu, mit laufender Zeit. Jetzt:
  - Nach „fertig“ startet für dasselbe Gerät 3 Minuten lang keine neue Kachel.
  - Das Beenden wird nach 30 Sekunden noch einmal geschickt, falls ein Update zu spät ankam.
  - Solange Hauswerk nur noch die Ruhe am Ende abwartet, zeigt die Kachel „gleich fertig“ mit vollem Balken und ohne Countdown.

## 2026.12.13 – 2026-12-05

### Neu – Live-Kacheln je Empfänger
- **Für jede Home-Assistant-App einzeln:** Saugroboter, Mähroboter, Waschmaschine & Co., Bewässerung und Lüften lassen sich je App an- und abwählen – z. B. Mazors iPhone alles, Jules iPhone nur Waschmaschine & Co. Nichts gewählt = keine Live-Kacheln für diese App.
- **Wo:** Benachrichtigungen › Auf dem Handy › Live-Kacheln (alle Apps untereinander) oder direkt beim Empfänger (Übersicht › Empfänger › App › „Live-Kacheln“).
- **Probe je App:** „Probe“ neben der App schickt die Probe-Kachel nur an diese App.
- Wird eine Art bei einer App abgewählt, während eine Kachel läuft, verschwindet sie dort.
- Der Hauptschalter „Live-Kacheln“ schaltet weiter alles aus. Die bisherige Auswahl wird übernommen.

## 2026.12.12 – 2026-12-05

### Behoben – Live-Kacheln
- **„Ungültiger Wert bei live_channels.0“:** Eine App, die als Entität eingetragen ist (z. B. „Mazors iPhone“), ließ sich unter Live-Kacheln › An nicht wählen. Jetzt geht das.
- **Kachel kam bei allen Apps an:** Ohne gespeicherte Auswahl schickte Hauswerk Live-Kacheln an jede App, die irgendwo unter Benachrichtigungen steht, auch an Apps, die nur bei einzelnen Anlässen eingetragen sind (z. B. Jules iPhone), notfalls an alle Apps im Haus. Jetzt:
  - **mit Auswahl:** nur an die gewählten Apps;
  - **ohne Auswahl:** nur an die Apps unter den Standard-Empfängern – darunter steht, welche das sind;
  - nie mehr an alle Apps im Haus.

## 2026.12.11 – 2026-12-05

### Behoben – Live-Kacheln und Knöpfe bei der iPhone-App als Entität
- Seit Home Assistant 2025 gibt es die Home-Assistant-App zusätzlich als Entität, z. B. `notify.mazors_iphone`. War die App so als Empfänger eingetragen, meldeten die Live-Kacheln „erst eine App hinzufügen“. Außerdem kamen Nachrichten an sie ohne Knöpfe, Modul-Logo und „wichtig“.
- Jetzt erkennt Hauswerk die App hinter der Entität und sendet über ihren App-Dienst (`notify.mobile_app_mazors_iphone`): Live-Kacheln, Knöpfe in Nachrichten, Logo und „wichtig“ funktionieren. Unter Live-Kacheln › An steht die App mit ihrem Namen.

## 2026.12.10 – 2026-12-05

### Behoben – Live-Kacheln
- **„Keine Home-Assistant-App gewählt“,** obwohl die App als Empfänger eingetragen ist: Live-Kacheln suchten die App nur unter den Standard-Empfängern. Jetzt zählt jede Home-Assistant-App, die irgendwo unter Benachrichtigungen steht, auch bei eigenen Empfängern einzelner Anlässe. Ist gar keine eingetragen, gehen sie an alle Home-Assistant-Apps.

### Geändert – Benachrichtigungen übersichtlich
- **Eine Übersicht statt drei Reiter:**
  - **Kopf:** „32 an“, wer die Standard-Empfänger sind, wie viele wichtig sind, die Ruhezeit. Dazu Testnachricht, Vorlagen und am breiten Bildschirm die Tabelle.
  - **Empfänger** als kurze Zeilen: Name, „zugestellt 08:39“, ob Standard, wie viele Anlässe. Antippen öffnet die Einstellungen dieses Empfängers.
  - **Auf dem Handy:** Live-Kacheln und Ruhezeit & Verlauf als eigene Zeilen, Modul-Logo und Emojis als Schalter.
  - **Anlässe je Modul zugeklappt:** „Wachwerk · 14 von 15 an · 5 wichtig“. Erst antippen zeigt die Anlässe.
- **Klar, was wohin geht:** Über den Anlässen steht, dass sie an die Standard-Empfänger gehen. Hat ein Anlass eigene Empfänger, heißt es „→ nur Pushover“ statt „→ Pushover“.
- **Empfänger-Seite:** Die Anlässe stehen nach Modul gruppiert statt als eine lange Liste.
- Jede Unterseite hat oben „‹ Übersicht“.

## 2026.12.9 – 2026-12-05

### Geändert – Wartung
- **Handy:** Die Geräte-Gesundheit steht jetzt unter den Aufgaben (nach Fällig, Demnächst und Später) statt dazwischen. Auf dem Tablet bleibt sie in der linken Spalte.
- **Neue Aufgabe:** „Zuletzt erledigt“ ist leer statt mit dem heutigen Datum vorbelegt. Leer heißt „noch nie erledigt“ – mit Intervall ist die Aufgabe dann gleich fällig; ein Hinweis unter dem Feld sagt das.

## 2026.12.8 – 2026-12-05

### Neu – Wartung › Geräte-Gesundheit: Gerät antippen
- Jedes Gerät in der Liste (offline, Batterie schwach, Funk schwach, alle Batterien) öffnet ein Fenster mit:
  - **Erreichbarkeit:** „Nicht erreichbar seit 02.12., 14:05 (vor 3 Tagen)“, „Teilweise erreichbar – 2 von 5 Werten fehlen“ oder „Erreichbar · zuletzt gemeldet vor 4 Min.“
  - **Integration:** Name, Kennung und Zustand („läuft“, „versucht neu zu verbinden“, „Fehler beim Einrichten“ samt Grund). Bei Problemen ein Tipp passend zur Integration, z. B. Homematic, Zigbee (ZHA, Zigbee2MQTT), Hue, Shelly, Tasmota, ESPHome, FRITZ!, Roborock.
  - **Gerät:** Hersteller, Modell, Firmware und über welches Gerät es verbunden ist (z. B. „über CCU3“).
  - **Werte:** alle Entitäten des Geräts mit Zustand und wann sie sich zuletzt geändert haben – nicht erreichbare zuerst. Antippen öffnet die Entität in Home Assistant.
  - **In Home Assistant öffnen** (für Administratoren) springt zur Geräteseite.

## 2026.12.7 – 2026-12-04

### Entfernt – Widgets auf der Startseite
- Die Startseite ist jetzt fest, ohne „Anpassen“, „Widget hinzufügen“ und Einstellung „Widgets der Startseite“.
- **Tablet:** Die Auswahl „Startseite: Wand-Startseite / Widgets“ unter Dieses Tablet und der Knopf „Widgets anzeigen“ entfallen.
- **Was bleibt:** Die Startseite zeigt wie bisher Wetter, „Jetzt wichtig“ und die Modul-Kacheln. Gespeicherte Widgets bleiben in der Sicherung erhalten, werden aber nicht mehr angezeigt.

### Geändert
- **Wartung › Geräte-Gesundheit** mit Herz: rotes Herz, wenn alles gut ist, Herz mit Puls in Orange bei Auffälligem, in Rot, wenn ein Gerät offline ist.

## 2026.12.6 – 2026-12-04

### Minimal Control ist jetzt das Design von Hauswerk
- Der Schalter „Minimal Control (Test)“ unter Darstellung entfällt. Jedes Gerät zeigt das neue Design: Handy, PC und Tablet.
- Das frühere Layout ist für Nutzer nicht mehr erreichbar. Sein Code wird in den nächsten Versionen Schritt für Schritt entfernt.

### Neu – Putzwerk reinigt automatisch
- **Einstellungen › Putzwerk › Automatisch reinigen:** Fällige oder noch nie gereinigte Räume der aktiven Karte werden höchstens einmal am Tag gereinigt.
- **Wann:** wenn das Haus lange genug leer ist (Standard 15 Min.) oder zur Startzeit. Zeitfenster (Standard 9–18 Uhr) und Wochentage (Standard Mo–Sa) sind wählbar.
- **Nur wenn:** der Roboter in der Station steht, mindestens 50 % Akku hat und kein Fehler ansteht. Nicht bei Gästen oder Party; im Urlaub nur, wenn eingeschaltet.
- **Kommt jemand heim,** fährt er bei einer automatisch gestarteten Reinigung zurück in die Station (abschaltbar).
- Standard: aus.

### Neu – Wochenbericht vollständig
- **🧹 Putzwerk:** wie oft gesaugt (Minuten, Fläche, Fehler), welche Räume liegen geblieben sind, welches Verbrauchsmaterial bald fällig ist.
- **🛡️ Wachwerk zusätzlich:** Internet- und Stromausfälle der Woche mit Dauer, Geräte, die ein Problem melden.

### Neu – Heizkosten je Raum und Monat (Heizwerk › Bericht › Energie & Kosten)
- Rangfolge der Räume für **diesen und letzten Monat** mit Euro (bzw. kWh), Anteil und Balken.
- **Ein Spartipp je Raum,** wo es einen gibt: oft gelüftet (lieber stoßlüften), oft wärmer als gewollt, hohe Durchschnittstemperatur (1 °C weniger spart etwa 6 %) oder fast den ganzen Tag auf Komfort.
- Die Wärme eines Tages wird nach den Ventil-Stunden auf die Räume verteilt. Das ist eine Schätzung, kein Zähler je Raum.

### Neu – Wachwerk › Garten-Wache mit Bildleiste
- Bei jeder erkannten Person bzw. jedem Fahrzeug speichert Wachwerk ein Standbild. Die Karte Garten-Wache zeigt die Bilder von heute als Leiste mit Uhrzeit; ein Tipp öffnet das Bild groß.
- Die Bilder liegen im Ordner `hauswerk_cam` von Home Assistant, sind nur angemeldet abrufbar und werden nach 7 Tagen gelöscht (höchstens 300).

### Neu – Urlaub aus einem Guss (Einstellungen › Haus › Urlaub & Abwesenheit)
- Alles, was im Urlaub passiert, steht in einem Fenster: Heizen, Rollläden, Licht, Alarmanlage, Saugroboter.
- **Licht-Simulation:** zeigt, in wie vielen Licht-Profilen sie an ist, und schaltet sie mit einem Knopf in allen ein.
- **Alarmanlage:** zu Urlaubsbeginn scharf (abwesend), nach der Rückkehr wieder unscharf, sobald der Urlaub vorbei und jemand zu Hause ist. Standard: aus.
- **Saugroboter:** bleibt im Urlaub in der Station, außer „Saugroboter reinigt auch im Urlaub“ ist an.

### Neu – Sicherung der Einstellungen (Einstellungen › System › Sicherung)
- **Sicherung herunterladen:** alle Einstellungen und alles Gelernte aller Module als eine JSON-Datei. Nicht dabei sind Protokoll und Wartungs-Fotos.
- **Wiederherstellen:** Datei wählen, prüfen (Datum, Version, Bereiche), bestätigen. Hauswerk startet dafür kurz neu.
- Nur für Administratoren.

### Neu – Wartung › Geräte-Gesundheit
- **Über alle Geräte in Home Assistant:** nicht erreichbar seit mindestens 1 Std. (mit Dauer), Batterie schwach (Grenze aus den Einstellungen) und Funk schwach (ab −85 dBm). Handys und Tablets mit der Home-Assistant-App zählen nicht.
- **Anzeige:** oben die Anzahl je Art; „Alle Batterien“ zeigt jeden Akku- bzw. Batteriestand.

### Behoben – Tablet
- **Rechts abgeschnitten:** Manche Kiosk-Browser (Fully mit Zoom) gaben Hauswerk mehr Breite, als zu sehen ist. Hauswerk passt sich jetzt der sichtbaren Breite an.
- **Größe „Groß“ bzw. „Kompakt“** vergrößert bzw. verkleinert die Seite, ohne dass sie rechts hinausragt.

## 2026.12.5 – 2026-12-04

### Geändert – Versionsnummern JJJJ.MM.Nr
- Versionen heißen jetzt **Jahr.Monat.Nummer** – die Nummer zählt im Monat hoch, im neuen Monat beginnt sie wieder bei 1 (Januar: 2027.1.1).
- Der Dezember beginnt mit **2026.12.5**: Die Nummer muss größer sein als die 4 aus „2026.12.04.1“, sonst hielte HACS die neue Version für älter und böte kein Update an.

## 2026.12.04.1 – 2026-12-04

### Geändert – neue Versionsnummern
- Hauswerk zählt Versionen jetzt nach Datum: **JJJJ.MM.TT.Nr**, also Tag der Veröffentlichung und laufende Nummer am Tag. Diese Version ist 2026.12.04.1, die nächste heute wäre 2026.12.04.2, morgen 2026.12.05.1. Die bisherige Zählung endet mit 0.151.2. HACS erkennt die neuen Nummern als neuer und bietet Updates wie gewohnt an.

### Neu – Live-Kachel für den Mähroboter
- Solange der Mähroboter unterwegs ist, zeigt das iPhone eine Live-Kachel: „mäht seit 14:05“, „fährt heim – Regen“ (mit dem Grund der Mähpause), „pausiert“ oder „braucht Hilfe: …“. Dazu der Akku als Balken und in Prozent. Steht er in der Station oder ist Winterpause, verschwindet sie.
- Ein- und ausschalten unter Benachrichtigungen › Empfänger › Live-Kacheln › Für „Mähroboter“.

## 0.151.2 – 2026-12-04

### Geändert – Tablet-Startseite
- **Linke Spalte breiter:** Uhr, Wetter mit Stundenvorhersage und „Jetzt wichtig“ haben jetzt etwa ein Drittel der Breite (360–460 px statt fest 320 px). Die Stundenvorhersage wird nicht mehr abgeschnitten, Hinweise brechen seltener um.

## 0.151.1 – 2026-12-04

### Behoben – Putzwerk: Roboter fuhr nach einer Wisch-Einstellung los
- Nach dem Umstellen von Wisch-Modus, Wisch-Intensität oder Saugstärke meldet der Roborock kurz einen anderen Zustand, zum Teil „saugt“, obwohl er in der Station steht und lädt. Putzwerk hielt das für einen Start aus der App: Es hielt ihn an, öffnete die Garage und ließ ihn „weiterfahren“. Damit fuhr er wirklich los.
- **Jetzt:**
  - Einstellungen aus Hauswerk laufen über Putzwerk. 60 Sekunden danach zählt ein Zustandssprung nicht als Start, und das Tor bleibt zu.
  - Bei einem Start aus der App prüft Putzwerk 3 Sekunden lang, ob er das Ladegerät wirklich verlässt. Lädt er noch, passiert nichts.
  - Weitergefahren wird nur, wenn Putzwerk ihn tatsächlich angehalten hat.
  - Kurze Zustandssprünge ohne Raum und Fläche landen nicht mehr als „Fahrt“ im Fahrtenbuch.
- Unter Verlauf › Zuletzt steht jetzt jeder Zustandswechsel des Roboters, z. B. „In der Station → Bereit“, damit man solche Fälle nachvollziehen kann.
- **Auswahlfelder:** Solange eine Auswahl auf der Putzwerk-Seite offen ist, baut sich die Seite nicht neu auf.

## 0.151.0 – 2026-12-04

### Neu – Live-Kacheln auf dem Sperrbildschirm
Solange etwas läuft, zeigt das iPhone eine Live-Aktivität auf dem Sperrbildschirm, ab iPhone 14 Pro auch in der Dynamic Island. Android zeigt ein Live Update. Die Kachel aktualisiert sich, zählt selbst herunter und verschwindet, wenn es vorbei ist.
- **Saugroboter:** „saugt · Küche“, „fährt zur Station“, „Wischpad nass machen“ oder „braucht Hilfe“, dazu der Akku. Bei einer Raumreinigung zeigt ein Balken, wie viele Räume schon dran waren. Endet, wenn er in der Station steht.
- **Waschmaschine & Co. (Kraftwerk › Geräte):** Fortschritt nach der gelernten Dauer und ein Countdown bis „fertig ≈ 14:20“, dann „Ende wird geprüft“. Danach kommt wie bisher die Fertigmeldung.
- **Bewässerung:** welche Zone gießt (Etappe, wie viele Zonen danach) und ein Countdown bis zum Ende. Auch bei „Stopp“ verschwindet die Kachel.
- **Lüften:** je Raum ein Countdown bis „genug gelüftet“, danach „Fenster schließen – …“. Endet, wenn das Fenster zu ist; nachts bei gewollt offenem Fenster keine Kachel.
- **Einstellungen › Benachrichtigungen › Empfänger › Live-Kacheln:**
  - an oder aus, und wofür (Saugroboter, Waschmaschine & Co., Bewässerung, Lüften)
  - an welche Home-Assistant-Apps (keine gewählt = alle)
  - **Probe-Kachel (2 Min.)** zum Ausprobieren
- **Voraussetzungen:** Home-Assistant-App mit iOS 17.2 oder neuer und Home Assistant 2026.7 oder neuer. In den iPhone-Einstellungen › Apps › Home Assistant muss „Live-Aktivitäten“ an sein.
- **Grenzen:** Gleicher Inhalt wird nicht erneut gesendet, reiner Fortschritt höchstens jede Minute (Waschmaschine alle 5 Min.), weil iOS zu häufige Updates bremst. Eine Kachel hält höchstens 8 Stunden (Vorgabe von Apple).

### Geändert
- **„Leuchte nicht erreichbar“ und „Rollladen nicht erreichbar“** nennen jetzt den Raum, z. B. „Fenster im Raum Küche meldet sich seit 15 Min. nicht – Funk oder Strom prüfen“. Steckt der Raum schon im Namen, entfällt der Zusatz.

## 0.150.0 – 2026-12-04

### Neu – Putzwerk › Garage
- **Tor während der Fahrt zu:** Ist der Roboter losgefahren, schließt die Garage nach 60 s wieder (einstellbar 15–600 s). Fährt er zurück zur Station, öffnet sie rechtzeitig: wenn er fertig ist, der Akku leer ist oder er zwischendurch absaugen bzw. laden fährt. Danach schließt sie wie bisher, wenn er in der Station steht. Solange er nach „Rausfahren“ vor der Station wartet, bleibt sie offen. Standard: an, abschaltbar unter Einstellungen › Putzwerk › Garage › „Nach dem Ausfahren schließen“.
- **Station ohne Strom:** Ohne Strom fährt der Roboter von selbst aus der Station.
  - Putzwerk erkennt das am Ladestatus (lädt nicht, obwohl der Akku nicht voll ist) bzw. am Status „Ladegerät getrennt“ und öffnet das Tor nach 20 s – bevor er losfährt.
  - Dazu kommt die Meldung „Saugroboter-Station ohne Strom“ (Anlass „Saugroboter braucht Hilfe“).
  - Verlässt der Roboter die Station ohne Start, öffnet das Tor sofort.
  - Standard: an, abschaltbar unter „Station ohne Strom“.

## 0.149.0 – 2026-12-04

### Neu – Putzwerk › Rausfahren (Wischpad nass machen)
- **Knopf „Rausfahren“** im Kopf von Putzwerk, solange der Roboter in der Station steht. Putzwerk öffnet die Garage, der Roboter fährt ein Stück aus der Station und hält an.
- Im Kopf steht dann **„Wischpad nass machen“**. Danach tippst du **„Reinigung starten“** für die ganze Karte. Oder du wählst unter Räume einzelne Räume aus, auf Wunsch mit 2× bzw. 3×.
- Solange er draußen wartet, bleibt die Garage offen. Die Fahrt zählt als „von Hauswerk“.
- Wie weit er herausfährt, stellst du unter Einstellungen › Putzwerk › Saugroboter ein (Standard 6 s, 2–30 s).

## 0.148.2 – 2026-12-04

### Behoben – Putzwerk › Räume
- **Räume zählten als gereinigt, ohne dass er dort war.**
  - Kam der Roboter zwischendurch in die Station, zählte Putzwerk alle geplanten Räume bzw. die ganze Karte als gereinigt.
  - Windfang und Flur zählten schon beim bloßen Durchfahren.
  - Jetzt zählt ein Raum erst, wenn der Roboter laut Sensor „Aktueller Raum“ mindestens 90 Sekunden darin gesaugt hat. Bei einer Raumreinigung zählen nur die gewählten Räume. Ohne Raumsensor wie bisher: die geplanten Räume, bei einer Fahrt aus der App ab 10 Minuten die ganze Karte.
- **„Wird gerade gereinigt“ an der falschen Kachel:** Die Kopfzeile nahm den Raum live, die Kachel einen älteren Stand. Jetzt kommen beide live aus Home Assistant. Räume, die in dieser Fahrt schon dran waren, zeigen „gerade gereinigt“.
- **Neustart von Home Assistant mitten in der Fahrt:** Die Fahrt samt gezählter Räume bleibt erhalten. „Nicht erreichbar“ beendet keine Fahrt mehr. Eine Fahrt, die schon lief, bevor Home Assistant startete, wird erkannt, ohne den Roboter anzuhalten.

### Neu
- **Putzwerk in Bereiche aufgeteilt wie Heizwerk:**
  - **Räume:** die Raum-Kacheln mit Reinigen, dazu die Karte.
  - **Roboter:** Akku, Saugstärke, Wischen, Garage und Verbrauchsmaterial.
  - **Verlauf:** Woche, letzte Fahrten und Zuletzt.
  - Die Leiste oben zeigt „4 fällig“, „saugt“ bzw. „Wartung“.
  - Neue Adressen: `/hauswerk/putzwerk/roboter` und `/hauswerk/putzwerk/verlauf`.
- **Tablet im Dunkelmodus:** Steht Android bzw. Fully auf dunkel, zeigt Hauswerk bei „Nach Sonnenstand“ auch tagsüber sein dunkles Design. Bisher kam das helle Design, und Android dunkelte es selbst ab (schwarze Karten, weiße Auswahlfelder).
- **Durchgänge je Raumreinigung:** Neben „Reinigen“ wählst du **1×, 2× oder 3×** – wie in der Roborock-App: die Räume so oft hintereinander, dann zurück zur Station. Die Wahl merkt sich jedes Gerät. Im Kopf der Räume steht „· 2×“.

## 0.148.1 – 2026-12-04

### Behoben – Tablet
- **Halb dunkel, halb hell:** Bei hellem Design (z. B. „Nach Sonnenstand“ tagsüber) dunkelte Android bzw. Fully die Seite von sich aus ab. Karten wurden schwarz, der Hintergrund heller als die Karten. Auswahlfelder, Therme-Bild, Warmwasser und Diagramm-Linien blieben grell weiß. Hauswerk sagt dem Browser jetzt, welches Design es zeigt, und wird nicht mehr nachträglich abgedunkelt. Wer am Tablet immer dunkel möchte: Einstellungen › Darstellung › Dieses Tablet › „Dunkel“.
- **Keine Lücken mehr (Wachwerk, Putzwerk):** Die Karten stehen in Spalten statt in Reihen. Unter kurzen Karten wie „Türen & Tore“ oder „Wetter & Warnungen“ bleibt kein leerer Platz mehr bis zur Höhe der Nachbarkarte.
- **Putzwerk am Tablet:**
  - Feste Spalten: Räume, Garage und Verbrauchsmaterial · Roboter und Woche · Karte, letzte Fahrten und Zuletzt.
  - Saugstärke in einer Zeile.
  - Die Etagen-Knöpfe (OG, DG, EG) stehen nebeneinander.
  - Die doppelte Auswahl „Karte“ im Roboter entfällt; die Etage wählst du über die Knöpfe.
  - Die Kopfzeile wiederholt „saugt Räume“ nicht mehr.
  - Auswahlfelder in den Farben des Designs.

## 0.148.0 – 2026-12-04

### Neu – Putzwerk mit Räumen (wie Modul 21 „Saugroboter“ von Strom & Wärme)
- **Räume:** Putzwerk holt die Räume von der Karte des Roboters (Roborock, alle Etagen-Karten: EG, OG, DG). Je Raum eine Kachel mit **zuletzt gereinigt** und **Ampel**: grün, gelb ab dem Ziel, rot ab dem Doppelten. Oben steht „Alles sauber“, „4 Räume sind fällig“ oder „Wird gerade gereinigt: Küche“.
- **Raumreinigung mit einem Tipp:** Räume antippen (oder **Fällige wählen**), dann **Reinigen**. Die Garage öffnet vorher wie beim normalen Start. Räume einer anderen Etage: Putzwerk wechselt erst die Karte, aber nur in der Station.
- **Jede Fahrt zählt**, auch aus der App, per Taste oder nach Zeitplan. Über den Sensor „Aktueller Raum“ merkt sich Putzwerk, welche Räume wirklich dran waren. Bei einer Raumreinigung zählt bloßes Durchfahren nicht. Bei einer Fahrt aus der App ohne Raumangabe zählt die ganze Karte.
- **Fortschritt:** Im Kopf steht während der Fahrt „in Esszimmer · 50 % der Räume“.
- **Karte:** Das Kartenbild des Roboters für die aktive Etage, mit aktuellem Raum. Antippen öffnet es groß.
- **Woche:** Fahrten, Minuten, Fläche und Fahrten mit Fehler der letzten 7 Tage, dazu je Tag eine Zeitleiste (0–24 Uhr).
- **Letzte Fahrten:** mit Räumen, Fläche und Dauer, Herkunft („von Hauswerk“ oder „App, Taste oder Zeitplan“) und Fehler.
- **Meldung „fertig“** nennt jetzt die Räume („Robiboter fertig – Küche, Esszimmer · 11 m² · 21 Min.“).
- **Startseite:** Die Putzwerk-Kachel zeigt „4 Räume fällig“ bzw. den Raum, in dem er gerade saugt.
- **Einstellungen › Putzwerk › Räume:** ein Ziel für alle („alle 3 Tage“), je Raum eigener Name (aus „Room 16“ wird z. B. „Bad oben“), eigenes Ziel und Ausblenden. Dazu der Knopf „Räume neu vom Roboter laden“.

### Behoben
- **Garage des Saugroboters ging sofort wieder zu.** Nach „Saugen“ stand der Roboter noch einige Sekunden in der Station. Weil er dort schon seit Stunden stand, schloss Putzwerk das Tor gleich wieder, und der Roboter kam nicht raus.
  - Jetzt schließt das Tor frühestens die eingestellte Zeit nach dem Öffnen (mindestens Öffnungszeit + 2 Minuten) und nach der Rückkehr in die Station, nie während einer Fahrt.
  - **Öffnen wird nur einmal angetippt.** Ein zweiter Start oder die Rückfahrt schickt keinen weiteren Öffnen-Befehl, solange das Tor noch fährt oder sich noch nicht als offen meldet.

## 0.147.0 – 2026-12-04

### Neu – Modul Putzwerk (Saugroboter)
- **Eigenes Modul** mit türkisem Logo in der Leiste, Seite **Saugroboter** (`/hauswerk/putzwerk/saugroboter`) und Reiter **Putzwerk** unter Einstellungen. Gedacht für den Roborock, geht mit jedem Saugroboter in Home Assistant.
- **Seite:** Kopf mit Zustand groß („In der Station“, „Saugt“, „Braucht Hilfe“), darunter Status, Akku, Garage und letzte Reinigung; Knöpfe **Saugen** bzw. **Pause**, **Zur Station**, **Finden**. Karten für den Roboter (Akku, Mopp und Wassertank, **Saugstärke**, **Wisch-Modus** und **Wisch-Intensität** zum Umstellen), **Garage** (offen/zu, Öffnen/Schließen), **Reinigungen** (diese Woche, die letzten Durchläufe, insgesamt), **Verbrauchsmaterial** (Haupt- und Seitenbürste, Filter, Sensoren – fällig in Rot) und **Zuletzt**. Am Tablet dreispaltig. Kachel auch auf der Startseite (Minimal Control).
- **Garage (z. B. Aqara Rollo-Antrieb E1):**
  - **Start über Putzwerk:** erst öffnet die Garage, dann fährt der Roboter los (wartet, bis sie offen meldet, höchstens 25 s).
  - **Start aus der Roborock-App oder nach Zeitplan** bei geschlossener Garage: Putzwerk hält den Roboter sofort an, öffnet die Garage und lässt ihn weiterfahren (abschaltbar).
  - **Rückkehr:** Fährt er zur Station und die Garage ist zu, öffnet sie. Steht er in der Station, schließt sie nach 60 s (einstellbar) – nie, solange er unterwegs ist.
- **Meldungen:** „Robiboter fertig – 11 m² · 21 Min.“ und „Robiboter braucht Hilfe“ (Fehler am Roboter oder an der Station, Wassertank leer) – neue Anlässe unter Benachrichtigungen › Putzwerk. Starts, Garage und Fehler stehen im Protokoll (Filter Putzwerk).
- **Einrichtung:** Beim ersten Start sind dein Roborock („Robiboter“) und die Abdeckung „Saugroboter Garage“ eingetragen; änderbar unter Einstellungen › Putzwerk. Ohne Garage entfällt die Garagen-Steuerung, ohne Saugroboter ist Putzwerk aus.

### Behoben
- **Benachrichtigungen:** Der Wachwerk-Anlass „Stromausfall“ (0.144.0) teilte sich intern den Namen mit „Auffälliger Stromverbrauch & Störungen“ aus Kraftwerk – die Einstellung des einen galt für den anderen. Jetzt getrennt.

## 0.146.0 – 2026-12-04

### Geändert – Wachwerk: Geräte nur nach Zuteilung
- **Keine automatische Vergabe mehr:** Wachwerk nimmt nur noch die Geräte, die unter Wachwerk › Einstellungen zugeteilt sind. Neue Geräte in Home Assistant kommen nicht mehr von selbst dazu. **Ist ein Feld leer, ist die Funktion aus** – das Feld zeigt dann „leer = aus“.
- **Einmalige Übernahme:** Beim ersten Durchlauf nach dem Update (3 Min. nach dem Start von Home Assistant, damit alle Integrationen geladen sind) werden alle bisher automatisch gefundenen Geräte fest eingetragen: Rauch-, CO- und Wassermelder, Warnquellen, Türen & Tore, Garagentore, Alarmanlage, Klingel, Kamera, Markisen, Garten-Wache, Internet, Repeater, Strom-Zeugen, Problem-Sensoren, Kühlschrank und Pollenflug-Sensoren. Es ändert sich also nichts, bis du etwas entfernst. Im Protokoll steht „Wachwerk: Geräte fest zugeteilt“.
- **Geräte-Probleme:** Die Schalter in der Liste teilen einen Problem-Sensor zu bzw. nehmen ihn heraus; neue Problem-Sensoren erscheinen dort ausgeschaltet.
- **Pollenflug:** Die Sensoren sind jetzt unter Pollenflug wählbar.

## 0.145.0 – 2026-12-04

### Neu – Wachwerk › Mehrere Garagentore
- **Mehrere Tore wählbar** (Wachwerk › Einstellungen › Garagentore): je Tor eine Karte mit **eigener Bezeichnung** (z. B. „Garage hinten“ statt „Kontakt Garage 2“) und **„Zum Schließen“** – die Abdeckung des Tors, ein Knopf oder ein Impuls-Schalter aus einer Liste passender Geräte. Weitere Tore hinzufügen, einzelne entfernen; ohne Auswahl werden die Tore wie bisher automatisch gefunden.
- **Je Tor eigene Erinnerung am Abend** mit „Schließen“ und „Offen lassen“; „Offen lassen“ gilt nur für dieses Tor, selbst schließen nach 15 Min. ebenso.
- **Die Bezeichnung gilt überall in Wachwerk:** Türen & Tore (jedes offene Tor mit eigenem Knopf „Schließen“), Nachrichten, Zeitleiste „Heute“ und Protokoll.
- Die bisherige Auswahl (ein Tor) wird übernommen.

### Behoben – „Heizkörper bleibt kalt“ trotz „Später“
- Nach „Später“ bzw. „Entlüftet“ ruhte zwar die Nachricht, unter „Jetzt wichtig“ (Startseite, Tablet), an der Raumkachel und unter der Glocke stand „Heizkörper bleibt kalt“ aber weiter. Jetzt ruht auch der Hinweis bis dahin.

## 0.144.0 – 2026-12-03

Wachwerk überwacht mehr – alles wird automatisch erkannt und ist einzeln abschaltbar (Wachwerk › Einstellungen).

### Garten-Wache
- **Person oder Fahrzeug an der Kamera** (z. B. Reolink „Person“, „Fahrzeug“; Tiere zählen nicht): steht immer in der Zeitleiste „Heute“. Ist die Wache aktiv – Standard: niemand zu Hause oder nachts 22–6 Uhr, wählbar auch „nur nachts“, „nur wenn niemand da“ oder „immer“ –, kommt eine wichtige Nachricht mit Kamerabild.
- Dabei auf Wunsch Licht an. Die **Sirene** gibt es als Knopf „Sirene“ in der Nachricht (30 Sek.); selbst auslösen nur, wenn eingeschaltet.
- Karte **Garten-Wache** mit Kamerabild (antippen öffnet die Kamera), ob die Wache gerade aktiv ist, „Heute 2× Person · zuletzt 11:21“ und Knopf „Sirene“.

### Haus-Technik
- **Internet:** Ausfall wird gemerkt; ist es wieder da, kommt „Internet war 12 Min. weg“. **WLAN-Repeater** melden sich nach 10 Min. offline.
- **Stromausfall:** War Home Assistant länger als 10 Min. aus, kommt nach dem Start „Home Assistant war 23 Min. aus – vermutlich Stromausfall“. Gehen Smart Meter, Solarbank bzw. CCU zugleich offline, kommt „Stromausfall?“ und danach „Strom wieder da – war etwa 14 Min. weg“.
- **Geräte melden ein Problem:** alle Problem-Sensoren aus Home Assistant – Heizungs-Fehler (Überhitzung, Überlast …), Trouble Codes, 3D-Drucker, Automower, Saugroboter, Smart Irrigation, ZigBee-Hub, Raspberry-Pi-Stromversorgung, Backup – ab 2 Min. als Nachricht. Einzelne lassen sich ausblenden (Einstellungen › Geräte-Probleme).
- **Kühlschrank-Wächter** über die Messsteckdose: 3 Std. ohne Strom → „Kühlschrank aus?“, 2 Std. ohne Pause → „läuft durch – Tür offen?“ (beides einstellbar).
- Karte **Haus-Technik** mit Problemen, Internet (letzter Ausfall), Repeatern als Punkte, Strom und Kühlschrank (jetzt in W). Auffälliges zählt im Kopf mit.

### Draußen
- **Frostschutz außen:** abends um 18:00 Uhr (Oktober–April), wenn in der Nacht Frost kommt – „Frost heute Nacht (−3 °C) … Außenwasserhahn zu, Gartenleitung leer, Kübelpflanzen rein?“.
- **UV & Hitze:** morgens um 09:00 Uhr ab UV-Index 6 bzw. 30 °C (einstellbar). Der UV-Index kommt aus der Stunden-Vorhersage, sofern der Wetterdienst ihn liefert.
- Karte **Draußen** mit dem tiefsten Wert der Nacht sowie UV und Höchstwert von heute.

Neue Anlässe unter Benachrichtigungen › Wachwerk: Person im Garten (wichtig), Internet & WLAN, Stromausfall (wichtig), Gerät meldet ein Problem, Kühlschrank (wichtig), Frost heute Nacht, UV & Hitze.

## 0.143.0 – 2026-12-03

### Neu – Wachwerk › Pollenflug
- **Pollenflug auf der Wachwerk-Seite:** Hasel, Erle, Esche, Birke, Gräser, Roggen, Beifuß und Ambrosia aus der Integration „DWD Pollenflug“ (automatisch erkannt) – je Pollenart ein Balken für heute, morgen und übermorgen in der Farbe der Stufe (gering grün, mittel orange, hoch rot) und die Stufe von heute in Worten. Gewählte Pollen stehen oben mit Glocke; Pollen ohne Belastung werden nicht gelistet.
- **Warnung nur für die gewählten Pollen** (Wachwerk › Einstellungen › Pollenflug oder Karte antippen): Pollen antippen (zeigt die Stufe von heute mit an) und die Stufe wählen – gering, gering–mittel, mittel (Standard), mittel–hoch oder hoch. Wird sofort gespeichert.
- **Einmal am Tag** um 07:00 Uhr (einstellbar) kommt „Pollenflug: Birke mittel bis hoch“ mit heute und morgen und dem Tipp, tagsüber die Fenster zu lassen. Auf Wunsch auch schon am Vortag („Morgen Pollenflug: Birke“). Ohne Auswahl wird nur angezeigt.
- Neuer Anlass „Pollenflug“ unter Benachrichtigungen › Wachwerk; der Tag steht in der Zeitleiste „Heute“.

## 0.142.3 – 2026-12-03

### Geändert – Lichtwerk
- **Nicht erreichbare Leuchten mit dezentem rotem Rahmen** – zusätzlich zum Warnzeichen und „nicht erreichbar“. Überall in Lichtwerk: Kacheln (Minimal Control, detailliert, kompakt), ausgeschaltete Lichter, Räume und Wand-Kacheln am Tablet.

## 0.142.2 – 2026-12-02

### Behoben – „Heizkörper entlüften“ kam immer wieder
- **Quittiert heißt jetzt Ruhe für 14 Tage:** Nach „Quittieren“ bzw. „Erledigt“ bei „Heizkörper entlüften: …“ legt Hauswerk die Aufgabe für diesen Raum 14 Tage nicht neu an – auch nicht nach einem Neustart von Home Assistant oder wenn der Raum zwischendurch warm war und das Ventil danach wieder lange offen steht. Ebenso lange kommt keine Nachricht „Heizkörper bleibt kalt“ für den Raum. Gilt für alle aus Meldungen abgeleiteten Aufgaben (z. B. Kühlschrank abtauen).
- **Knöpfe in der Nachricht „Heizkörper bleibt kalt“:** „Entlüftet“ (quittiert die Wartung, 14 Tage Ruhe) und „Später“ (morgen wieder).

### Neu – Wartung › Später
- **„Später“ neben „Erledigt“** bei jeder fälligen Aufgabe – auch bei automatischen (Batterie, Geräte, entlüften): Morgen, in 3 Tagen, in 1 Woche oder in 2 Wochen. Die Aufgabe steht dann unter „Demnächst“. Bei „Heizkörper entlüften“ ruht solange auch die Meldung „Heizkörper bleibt kalt“.

## 0.142.1 – 2026-12-02

### Behoben – Beetwerk › Bewässerung › Übernahme
- **„Abschalten“ schien nichts zu tun:** Die Automation wurde in Home Assistant abgeschaltet, das Fenster zeigte aber weiter „aktiv“ – es las den Stand nur aus der letzten Meldung von Beetwerk. Jetzt kommt der Zustand live aus Home Assistant; nach dem Tippen steht sofort „aus“ und „Einschalten“.
- Eine fehlerhafte Automation (in Home Assistant „nicht verfügbar“) steht als „nicht verfügbar – Fehler in der Automation“ da statt als „aus“ und hat keinen Knopf.

## 0.142.0 – 2026-12-02

### Minimal Control (Test) – Einstellungen
- **Kopf je Bereich** (Haus, Heizwerk, Rollwerk, Kraftwerk, Lichtwerk, Beetwerk, Wachwerk, System) mit dem Logo des Moduls als blasses Hintergrund-Symbol: groß „4 prüfen“ (orange) bzw. „Alles eingerichtet“ (grün), darunter die ersten Punkte, wie viele Einstellungen es gibt und was zuletzt geändert wurde.
- **Experte** ist jetzt ein Feld im Kopf („Experte an/aus“). Daneben führt „Zu Heizwerk“, „Zu Rollwerk“ … direkt zur Seite des Moduls, im Bereich System „Protokoll“.
- **Ruhigere Gruppen:** Überschriften in normaler Schrift statt Großbuchstaben, Symbole in der Farbe des Bereichs, Werte rechts dezent. „Jetzt wichtig“ bzw. „Prüfen“ hat statt der orangefarbenen Fläche einen orangefarbenen Rand links; Hinweise erkennt man am orangefarbenen Symbol, der Text bleibt gut lesbar.
- Reiter oben als ruhige Felder; der gewählte ist umrandet.

### Behoben
- **Tablet:** In den Heizwerk-, Rollwerk-, Lichtwerk-, Beetwerk- und Wachwerk-Einstellungen klebten die Gruppen der rechten Spalte ohne Abstand aneinander.

## 0.141.0 – 2026-12-02

### Minimal Control (Test) – Wartung und Termine
- **Wartung:** Kopf mit dem Wartungs-Logo – groß „7 fällig“, „2 bald“ oder „Alles erledigt“ (rot, wenn etwas länger als 2 Wochen überfällig ist), darunter die ersten Aufgaben und die Kosten des Jahres. Dazu die Felder „Termin vereinbaren“, „Aufgabe“, „Zuletzt erledigt“ und „Einstellen“.
- **Aufgaben als ruhige Zeilen:** Symbol in der Farbe der Fälligkeit, Name, darunter Gerät bzw. Raum, Rhythmus und Stand („24 von 30 Durchläufe“). Wann es fällig ist, steht rechts. Ein Hinweis erscheint nur, wenn er zählt: Termin vereinbaren, Termin am …, Wetter passt bzw. passt nicht, „aus einer Meldung“. Darunter die Knöpfe Erledigt (bei fällig farbig), Anrufen, 1 Woche, Notiz/Foto. Antippen des Namens öffnet die Aufgabe zum Bearbeiten.
- „Später und aus den Geräten“ ist zugeklappt, dazu Kosten je Jahr. Am Tablet links Fällig, rechts Demnächst, Später und Kosten.
- **Termine als eigene Seite** (`/hauswerk/termine`; die Termine-Kachel der Startseite öffnet sie): Kopf „Morgen Müll“, „Heute“, „18:00“ bzw. „Frei“ mit dem nächsten Termin. **Müllabfuhr** als Felder je Abholung mit Symbol der Abfallart – die nächste hervorgehoben. **Diese Woche** als Leiste mit einem Punkt je Termin bzw. Müll. Darunter die nächsten 14 Tage nach Tagen; was gerade läuft, ist markiert. Am Tablet links die Tage, rechts Müll und Woche.

## 0.140.0 – 2026-12-02

Wachwerk: mehr Schutz und ein Blick auf den Tag.

- **Heute als Zeitleiste:** Tür auf und zu, Klingeln, Alarmanlage scharf und unscharf, Warnungen sowie Wasser und Rauch – mit Uhrzeit, neueste oben.
- **Bei Wasser:** Hauptwasser-Ventil schließen und gewählte Steckdosen (z. B. Waschmaschine) ausschalten. Die Nachricht nennt den Raum aus Home Assistant (Wachwerk › Bei Wasser).
- **Melder-Ausfall:** Meldet sich ein Rauch-, CO- oder Wassermelder 24 Std. nicht (einstellbar), kommt ein Hinweis. Neue Benachrichtigungsart „Melder stumm“.
- **Garagentor am Abend:** Ist das Tor ab Dunkelheit (spätestens 22 Uhr) noch offen, kommt eine Nachricht mit „Schließen“ und „Offen lassen“. Auf Wunsch schließt Wachwerk es 15 Min. später selbst. In der Ansicht gibt es den Knopf „Schließen“.
- **Klingel-Ruhezeit:** Von 21 bis 7 Uhr (einstellbar) wird der Gong leise bzw. stumm geschaltet, die Nachricht kommt trotzdem. Danach ist alles wieder wie vorher.
- **Hagelschutz:** Bei einer Hagelwarnung fahren die Rollläden herunter. Bei Sturm bleiben sie wie bisher oben, und offene Türen bleiben frei.

## 0.139.2 – 2026-12-02

### Geändert – Wachwerk übersichtlicher (Minimal Control)
- **Melder zusammengefasst:** statt einer Kachel je Melder (mit abgeschnittenen Namen) eine Karte mit je einer Zeile für Rauch & Hitze, CO / Gas und Wasser – „7 ruhig“ und ein grüner Punkt je Melder. Nur was auffällt, steht mit Namen da („Rauchmelder Flur EG – löst aus“ in Rot, nicht erreichbar in Orange). „alle ›“ öffnet die Liste aller Melder mit vollem Namen und Batterie.
- **Türen & Tore** als ruhige Liste mit vollem Namen, „zu“ bzw. „offen · 12 Min.“.
- **Tablet:** sechs gleich aufgebaute Karten in drei Spalten – Melder, Türen, Wetter & Warnungen, Alarmanlage, Klingel, Beim Gehen noch offen – auf einer Seite.
- „Noch nicht geklingelt“ steht dezent grau statt in Blau.

## 0.139.1 – 2026-12-02

### Geändert – Heizwerk › Therme im Tabletmodus (Minimal Control)
- **Das Wichtigste auf einen Blick:** links Anlage jetzt (etwas kleiner) und darunter der Abgleich mit den zwei wichtigsten Punkten, rechts die Heizkurve über die ganze Höhe – passt auf den Bildschirm, ohne abgeschnittene Legende oder Tabelle.
- **Heizkurve schlanker:** kurze Legende (Therme 1,4 · Beispiel · Bsp. FBH · gemessen · benötigt); die Tabelle bei −10/0/10 °C und die Erklärung stehen hinter „Werte & Erklärung“.
- **Abgleich antippen** öffnet alle Punkte. Benötigter Vorlauf und Heizkurve begleiten stehen darunter (scrollen).

## 0.139.0 – 2026-12-02

### Minimal Control (Test) – Heizwerk komplett, Berichte
- **Lüften:** Kopf mit dem Heizwerk-Logo als blasses Hintergrund-Symbol – groß „1 Raum lüften“, „1 lüftet“, „2 bald“ oder „Alles gut“, darunter welche Räume und der Richtwert („draußen 4 °C – Stoßlüften 10 Min.“). Die besten Lüftzeiten als Felder, „So lüftet Hauswerk“ und „Einstellen“. Räume als flache Kacheln in den Gruppen Jetzt lüften · Lüftet gerade · Alles gut: Symbol in der Farbe des Zustands (beim Lüften mit Fortschrittsring), Aussage und Restzeit, rechts Luftfeuchte groß und Wasser in g/m³. Darunter die Lüftzeiten der nächsten 24 Std. Antippen öffnet den Raum wie bisher.
- **Therme:** Kopf groß „Heizt · 50 °C“, „Warmwasser“, „Brenner aus“ bzw. „Störung“, darunter Außentemperatur, Heizkurve und Raumsoll der Therme; Felder Anlagendruck (orange bei zu niedrig bzw. hoch), Warmwasser Ist/Soll, „Einstellen“. Darunter Anlage jetzt, Heizkurve, Benötigter Vorlauf, Heizkurve begleiten, Abgleich. Tablet: links Anlage und Abgleich, rechts Heizkurve und Vorlauf.
- **Berichte (Heizwerk, Kraftwerk, Lichtwerk):** „Das Wichtigste“ wird zum Kopf mit dem Modul-Logo – groß „2 Hinweise“ bzw. „Alles gut“, die Hinweise darunter zum Antippen. Kennzahlen als ruhige Karten.
- **Kraftwerk › Bericht in den Energiefarben:** Solar, Haus, Netzbezug, Einspeisung und Akku haben in Balken, Monatsdiagramm, Jahr, Kosten und Kennzahlen dieselben Farben wie im Energiefluss.
- Im Tabletmodus scrollen Lüften, Therme und die Berichte bei Bedarf statt abzuschneiden.

## 0.138.0 – 2026-12-01

### Neu – Beetwerk › Bewässerung ausgebaut
**Anzeige**
- **Zonen-Kacheln:** Bodenfeuchte als Ring, Wasserbilanz als Balken (Minus orange, Plus grün), „zuletzt gestern 05:00 · 12 Min. · 85 l“, Zisterne-Symbol; beim Gießen die Restzeit, „Etappe 1/2“ bzw. „sickert ein“.
- **Diese Woche:** Gießplan der nächsten 7 Tage aus der Tagesvorhersage – gießen, gegossen, Regen reicht (mit mm), zu kalt, ausgesetzt, Winterpause; ein orangener Punkt zeigt die Hitze-Runde.
- **Fenster je Zone** (Kachel antippen): Stand, **Gießen 5 · 10 · 20 Min.** bzw. die berechnete Dauer, Boden jetzt, Wasserbilanz, Liter der Woche, **Bodenfeuchte der letzten 7 Tage** mit Markierung jedes Gießens, Multiplikator, Berechnen, Bilanz 0, zuletzt gegossen.

**Gießen klüger**
- **Regenmenge statt Ja/Nein:** Ausgelassen wird eine Zone, wenn der erwartete Regen der nächsten 24 Std. (Menge × Wahrscheinlichkeit) ihren Bedarf deckt – ab 80 % des Defizits der Wasserbilanz, bei Zonen ohne Bilanz ab 3 mm. Regnet es gerade, wird nicht gegossen.
- **Wetter:** unter 3 °C nicht gießen; ab 30 km/h Wind um je 1 Std. verschieben (höchstens 3×); **Hitze-Runde** abends (ab 30 °C, 19:00 Uhr, je Zone 5 Min. – alles einstellbar, Standard aus).
- **In Etappen gießen:** je Zone 2 oder 3 Etappen mit 10–45 Min. Pause zum Einsickern – gegen abfließendes Wasser.
- **Art je Zone** (Rasen, Beet, Hochbeet, Tropfschlauch, Kübel) und **Zonen ohne Smart Irrigation** mit festem Rhythmus („alle 2 Tage, 15 Min.“) – Einstellungen › Beetwerk › Bewässerung › Zonen.

**Schutz & Wasser**
- **Ventil-Wächter:** Bleibt ein Ventil 5 Min. länger offen als geplant – oder von Hand bzw. von einer Automation länger als 60 Min. –, schließt Beetwerk es und meldet es.
- **Leck-Erkennung** mit Durchflusszähler: fließt 5 Min. lang Wasser, obwohl kein Ventil offen ist, kommt „Wasser fließt – kein Ventil offen“.
- **Zisterne / Regentonne:** Füllstand im Garten; ist sie leer, werden Zonen aus der Zisterne ausgelassen und es kommt eine Meldung. Ihr Wasser kostet nichts – die Saison-Summe zeigt den Anteil aus der Zisterne getrennt.
- **Winterpause:** von November bis Februar bzw. ab dem ersten Frost im Oktober ruht der Gießplan. Dazu die Meldung „Gartenleitung entleeren und Außenhahn abstellen“ und eine Aufgabe in der Wartung. Mit dem Vegetationsbeginn (spätestens im April) läuft er wieder.

**Bedienung & Meldungen**
- **Aussetzen:** „Heute aussetzen“ und „3 Tage“ (z. B. nach frischer Saat), „fortsetzen“ hebt es auf.
- **Meldung nach dem Gießen:** „Gegossen: Rasen 12 Min. (85 l) · Ausgelassen: Beet – 6 mm Regen erwartet“ – neuer Anlass „Bewässerung“ unter Benachrichtigungen › Beetwerk (abschaltbar), dazu „Bewässerung: Ventil & Leck“ (Standard: wichtig).

## 0.137.0 – 2026-12-01

### Minimal Control (Test) – Beetwerk
- **Kopf** mit dem Beetwerk-Logo als blasses Hintergrund-Symbol: groß „Mäht · 64 %“, „In der Station“, „Winterpause“ bzw. „Braucht Hilfe“ in der Farbe des Zustands, darunter seit wann, worauf er wartet oder der nächste Start. Felder: gießt gerade (mit Restzeit), „Garten belegen“ bzw. „belegt bis 18:00 · frei geben“, Verschleiß und „Einstellen“.
- **Mähroboter-Karte:** das gezeichnete Bild im Zustand, Zustand groß, Akku als Balken; Knöpfe Mähen bzw. Pause, Zur Station, Feierabend, Winterpause bzw. Saison starten; Messer, Betriebsstunden und Bodenfeuchte als kleine Felder (orange, wenn fällig bzw. zu nass); darunter der Mähplan der nächsten 7 Tage. Antippen öffnet alle Details (Zeitpläne, Mähzeiten, Statistik).
- **Bewässerung als flache Kacheln je Zone:** Bedarf („12 Min.“) bzw. Restzeit beim Gießen, Wasserbilanz, rechts Gießen bzw. Stopp; „alle mit Bedarf“ in der Überschrift. Hinweis, wenn der Boden nach dem Gießen nicht feuchter wurde, und Wasser dieser Saison.
- **Grünlandtemperatursumme** im Stil der Karten.
- **Tablet:** Kopf in einer Zeile, links der Mähroboter, rechts Bewässerung und Grünlandtemperatursumme.

## 0.136.1 – 2026-12-01

### Neu – Wachwerk › Klingel
- **Schalter als Klingel:** Unter Wachwerk › Einstellungen › Alarmanlage, Klingel & Kamera lassen sich jetzt auch Schalter, Binärsensoren, Helfer (Ein/Aus) und Knöpfe als Klingel wählen – nicht nur Ereignisse. Schalter, Binärsensor und Helfer klingeln beim Einschalten (Ausschalten zählt nicht), Knöpfe und Ereignisse bei jedem Drücken.
- Schaltet die Klingel innerhalb von 5 s mehrmals, zählt das als ein Klingeln – eine Nachricht, ein Eintrag.

## 0.136.0 – 2026-12-01

### Minimal Control (Test) – Wachwerk
- **Kopf** mit dem Wachwerk-Logo als blasses Hintergrund-Symbol: groß und kurz „Alles ruhig“ (grün), „1 Warnung“ bzw. „1 Tür offen“ (orange) oder „Rauchalarm!“ (rot). Darunter in einer Zeile die Warnung, „4 Melder ruhig · 1 von 2 offen · Alarmanlage unscharf“. Felder „Warnung lesen“ (voller Text), „geklingelt vor 3 Std.“, Unwetterschutz aktiv und „Einstellen“.
- **Melder und Türen als flache Kacheln:** Symbol in der Farbe des Zustands, Name und rechts „ruhig“, „trocken“, „zu“ bzw. „offen · seit 12 Min.“. Ein auslösender Melder wird rot und pulsiert; nicht erreichbare grau. Darunter, was bei Rauch oder CO passiert (Rollläden hoch, Lichter an).
- **Wetter & Warnungen** mit Überschrift und Text jeder Warnung, Unwetterschutz und Vorhersage – oder „Keine Warnung aktiv“ mit Anzahl der Warnquellen.
- **Alarmanlage** mit Zustand groß und Knöpfen Abwesend · Zu Hause · Nacht bzw. Unscharf; **Klingel** mit „Zuletzt vor 3 Std.“ und einem Punkt je Klingeln der letzten Woche; **Beim Gehen noch offen**.
- **Tablet:** Kopf in einer Zeile, links Melder und Türen, rechts Warnungen, Alarmanlage, Klingel; die Seite scrollt bei Bedarf.

## 0.135.3 – 2026-12-01

### Behoben – iPhone
- **Datumsfelder ragten aus dem Fenster:** In Safari (iPhone/iPad) haben Datumsfelder eine feste Mindestbreite – z. B. unter Wartung › Aufgabe „Zuletzt erledigt“ und „von/bis“ standen sie über den Rand und überlappten sich. Jetzt passen sie sich der Breite an, überall in Hauswerk.

## 0.135.2 – 2026-12-01

### Behoben – Lichtwerk (Minimal Control)
- **Ablauftimer als Code:** Bei Licht über Bewegungsmelder stand in der Kachel „aus in <span data-lw-until=…“ statt „aus in 1:40“. Jetzt steht die Restzeit da und läuft sekundengenau herunter – am Handy und im Tabletmodus.

## 0.135.1 – 2026-12-01

### Behoben – Stockwerke aus Home Assistant
- **Alles stand im Erdgeschoss:** Lichtwerk nahm das Stockwerk aus Home Assistant nur, wenn dort eine Ebene (Zahl) eingetragen ist – sonst wurde es am Raumnamen erraten („Esszimmer“ → Erdgeschoss). Jetzt zählt das Stockwerk des Bereichs immer; ohne Ebene wird sie aus dem Namen des Stockwerks bestimmt (Untergeschoss/Keller, Erdgeschoss, Obergeschoss, Dachgeschoss).
- Die Überschriften tragen den Namen aus Home Assistant (z. B. „Untergeschoss“). Außenbereiche wie Garten und Vorgarten stehen weiter unter „Außen“.
- Das Stockwerk aus Home Assistant hat Vorrang vor einer früheren Zuordnung unter „Räume im Haus anordnen“; dort lässt sich nur noch für Räume ohne Stockwerk eins wählen, die Reihenfolge bleibt einstellbar. Gilt auch fürs Haus-Bild am Tablet und die Raumkacheln der Startseite.

## 0.135.0 – 2026-12-01

### Minimal Control (Test) – Lichtwerk neu aufgeteilt
- **Nach Stockwerk gruppiert:** Erdgeschoss, Obergeschoss, Dachgeschoss, Keller, Außen – in der Reihenfolge aus Lichtwerk › „Räume im Haus anordnen“, rechts je Stockwerk „2 an“. Am Handy und im Tabletmodus.
- **Tablet: flache Zeilen statt hoher Kacheln:** links die Lampe zum Schalten, daneben „Fenster · Küche“ mit Symbolen (HmIP, Bewegung, von Hand …), darunter Profil bzw. Grund und die nächste Schaltung; rechts „80 %“ bzw. „an“ in der Lichtfarbe oder dezent „aus“. Helligkeit als schmale Linie am unteren Rand. Vier Spalten ab 7 Lichtern – auch 14 Lichter passen auf eine Seite.

## 0.134.1 – 2026-12-01

### Geändert – Wartung
- **Zeitraum mit je einem Datumsfeld:** „von“ und „bis“ sind wieder je ein Feld – mit dem Kalender des Geräts statt Tag- und Monatsliste. Das Jahr spielt keine Rolle; gespeichert werden nur Tag und Monat, die Aufgabe gilt jedes Jahr.

## 0.134.0 – 2026-12-01

### Kraftwerk › Geräte neu
- **Kopf** wie bei den anderen Werken (Minimal Control): „1 läuft · 1 fertig“, darunter „Waschmaschine fertig gegen 14:20“ bzw. „Trockner fertig – ausräumen“; Felder für Haus jetzt, Überschuss („gute Zeit“) und „+ Gerät“.
- **Laufende und fertige Geräte groß:** Fortschrittsring mit dem Gerätesymbol (läuft: füllt sich · Ende wird geprüft: orange gestrichelt · fertig: grün, pulsiert leicht), groß „noch 1:00 Std.“ mit „fertig ≈ 14:28“, darunter Leistung, Energie, Pausen und Sonnenanteil.
- **Leistungskurve live** in der Kachel – Heizen, Pausen, Schleudern auf einen Blick; die gestrichelte Linie rechts zeigt, wann das Programm üblicherweise endet.
- **Bereite Geräte kompakt** als Zeile: „bereit · meist 1:55 Std. · 0,92 kWh“, in der Lernphase Punkte ●●○.
- **Beste Startzeit:** „Jetzt starten – Sonnenstrom reicht“ bei Überschuss, sonst „besser ab 11 Uhr“ bzw. „morgen ab 11 Uhr“ aus der Solar-Prognose.
- **Kosten und Sonnenanteil je Durchlauf:** „1:42 Std. · 0,82 kWh · 0,09 € · 64 % Sonne“ – gezählt wird während des Durchlaufs, wie viel des Hausverbrauchs gerade aus Solar bzw. Akku kommt; Kosten nur für den Netzanteil (Preis aus dem Energie-Dashboard). Dazu „Heute 2 Durchläufe · 1,8 kWh · 0,40 €“. Erfasst ab dieser Version.
- **Korrekturen nur auf Wunsch:** sichtbar bleibt „Gesehen“; „Läuft noch“, „Ist schon fertig“ und „Kein Durchlauf“ hinter „Stimmt nicht?“.
- **Fenster je Gerät** (Kachel bzw. Zeile antippen): große Leistungskurve mit Uhrzeiten, letzte Durchläufe mit Kosten und Sonnenanteil, was Kraftwerk gelernt hat, Korrekturen; Zahnrad führt zur Einrichtung.
- **Verbraucher jetzt** als gestapelter Balken mit Liste – ohne die Geräte der Fertigerkennung (stehen schon oben) und ohne Verbraucher unter 5 W.
- **Tablet:** links die großen Kacheln, rechts bereite Geräte und Verbraucher; die Seite aktualisiert sich live.
- Die Leistungskurven der letzten drei Durchläufe je Gerät werden gespeichert.

### Behoben – Wartung
- **Zeitraum ließ sich am Handy nicht eingeben:** Die Felder „von“ und „bis“ öffneten die Zahlentastatur ohne Punkt. Jetzt wählt man Tag und Monat aus zwei Listen (z. B. „15.“ und „Mär“).

## 0.133.0 – 2026-12-01

### Neu – Wartung: fester Zeitraum
- **Aufgaben mit „von – bis“:** Unter Wartung › Aufgabe › Wann lässt sich ein Zeitraum je Jahr eintragen (z. B. 15.03.–30.04., auch über den Jahreswechsel wie 01.12.–15.01.). Die Aufgabe wird zu Beginn fällig und soll bis zum Ende erledigt sein – einmal im Jahr. Ein Zeitraum hat Vorrang vor den Saison-Monaten.
- In der Liste steht dann „erledigen bis 30. April“ (in der letzten Woche mit „noch 3 Tage“) statt „x Tage überfällig“; rot wird sie erst nach dem Ende. Unter „wie oft“ steht „15.03.–30.04.“.
- Ist der Zeitraum verstrichen, ohne dass die Aufgabe erledigt wurde, kommt sie im nächsten Jahr wieder.

## 0.132.0 – 2026-12-01

### Minimal Control (Test) – Lichtwerk › Licht
- **Kopf** mit dem Lichtwerk-Logo als blasses Hintergrund-Symbol: „5 an“ groß, darunter „von 14“ und die nächste Schaltung („aus 23:00 (2 Lichter)“). Felder für „Niemand zu Hause – Licht an“, nicht erreichbar, von Hand und **Alle aus**.
- **Kachel je Leuchte:** Lampe in der echten Lichtfarbe zum Schalten (antippen), Name mit Raum („Decke · Küche“), Helligkeit groß („80 %“, „an“, „aus“), darunter Grund bzw. Ablauftimer und rechts die nächste Schaltung; eine dünne Leiste zeigt die Helligkeit dimmbarer Leuchten. Eingeschaltete Kacheln mit zartem Schimmer in der Lichtfarbe. Kleine Symbole für HmIP-Verknüpfung, Bewegung, von Hand, Nachtlicht, schaltet nicht und Batterie schwach. Antippen der Kachel öffnet Helligkeit & Farbe.
- **Tablet:** Kopf in einer Zeile, flache Kacheln zu dritt bzw. ab 7 Leuchten zu viert; bei vielen Leuchten scrollt die Seite.

## 0.131.1 – 2026-12-01

### Minimal Control (Test) – Kraftwerk
- **„Verbraucher jetzt“ steht jetzt unter Geräte** – oben, live aktualisiert, über den Geräten mit Fertigerkennung.
- **Energiefluss neu geordnet:** Tablet – Kopf in einer Zeile, links der Energiefluss über die ganze Höhe, rechts die Tageswerte (3 × 2 Kacheln) und darunter die Solar-Prognose; alles auf einer Seite. Handy – Kopf, Energiefluss, Tageswerte, Prognose.
- „Akku reicht bis ca. –“ erscheint nicht mehr, wenn gerade keine Zeit berechnet werden kann.

## 0.131.0 – 2026-12-01

### Minimal Control (Test) – Kraftwerk › Energiefluss
- **Kopf** mit dem Kraftwerk-Logo als blasses Hintergrund-Symbol: Solar jetzt groß (sonst Hausverbrauch), darunter Haus, Bezug bzw. Einspeisung und Akku. Felder „57 % autark heute“, „1,7 kW Überschuss – gute Zeit“ und „1 auffällig“ (öffnet die Hinweise). Aktualisiert sich live.
- **Feste Farben je Energieart** in Hell und Dunkel: Solar gedecktes Gold, Haus Blau, Netzbezug Violett, Einspeisung Grün, Akku Rosé – in Kopf und Tageswerten gleich.
- **Energiefluss** als ruhige Karte mit „live“, darunter wie lange der Akku reicht.
- **Heute** als Kacheln: erzeugt, verbraucht, Netzbezug, eingespeist, aus Akku, Kosten netto – je mit Symbol in der Farbe der Energieart. Dazu Solar-Prognose und Verbraucher jetzt.
- **Tablet:** Kopf in einer Zeile, links Energiefluss und Verbraucher, rechts Tageswerte (drei je Zeile) und Prognose; die Seite scrollt bei Bedarf.

## 0.130.1 – 2026-12-01

### Behoben – Minimal Control (Test)
- **Kopfzeile im hellen Design unlesbar:** Mit „Himmel nach Tageszeit“ (Darstellung) bekam die Kopfzeile morgens, abends und nachts weiße Schrift – Minimal Control zeichnet sie aber hell. Titel, „HAUSWERK“, Suche, Glocke und Zahnrad nutzen jetzt immer die Schrift- und Flächenfarben des Layouts.

## 0.130.0 – 2026-12-01

### Minimal Control (Test) – Rollwerk
- **Kopf** wie bei Heizwerk mit dem Rollwerk-Logo als blasses Hintergrund-Symbol: „2 offen“ groß in Rollwerk-Blau, darunter zu/teils offen und die nächste Fahrt („16:50 schließt (3)“). Felder für Sturmschutz, offene Tür (Aussperrschutz), beschattet, von Hand (antippen: Automatik übernimmt) sowie **Alle hoch** und **Alle runter**.
- **Kacheln je Rollladen:** kleines Fenster mit der Stellung, Name, Öffnungsgrad groß („offen“, „zu“, „55 %“, „fährt runter“), darunter der Automatikstatus mit Grund (grün = Automatik, violett = von Hand, grau = aus) und rechts die nächste berechnete Fahrt mit Pfeil. Kleine Symbole für Sturm, Tür offen, gekippt, Beschattung, Bewohner schläft und von Hand. Unten ↑ ■ ↓. Antippen öffnet „Höhe einstellen“; Sonnenstand-Berechnung und Fahrpläne bleiben unverändert.
- **Tablet:** Kopf in einer Zeile, flache Kacheln zu dritt bzw. ab 7 Rollläden zu viert; bei vielen Rollläden scrollt die Seite.
- Heizwerk-Kopf am Tablet: Zahl und Felder werden nicht mehr abgeschnitten, gekürzt wird nur der Satz.

## 0.129.2 – 2026-12-01

### Minimal Control (Test) – Heizwerk › Räume
- **Logo im Kopf als „Clipped Background Icon“:** groß, blass und leicht gedreht hinter dem Inhalt, vom rechten Kartenrand angeschnitten – statt als Kachel in der Ecke. Am Handy und im Tabletmodus.

## 0.129.1 – 2026-12-01

### Minimal Control (Test) – Heizwerk › Räume im Tabletmodus
- **Passt auf eine Seite – aufgeteilt wie Lüften:** Kopf in einer Zeile (Ø-Temperatur, nächster Wechsel, Anwesenheit, Fenster, Kamin, „+ Raum“), darunter flache Raumkacheln zu dritt bzw. ab 7 Räumen zu viert. Bei sehr vielen Räumen scrollt die Seite statt abzuschneiden.
- „Raum anlegen“ steht am Tablet als kleiner Knopf im Kopf statt als eigene Kachel; beim Kamin steht ab drei Räumen nur die Anzahl.

## 0.129.0 – 2026-12-01

### Minimal Control (Test) – Heizwerk › Räume
- **Statuskopf:** Ø-Temperatur groß in Heizungsfarbe, das Heizwerk-Logo in der Ecke, darunter „1 Raum heizt · Komfort um 06:00 (Wohnzimmer)“. Felder für Anwesenheit (zu Hause, abwesend, Urlaub, auf dem Heimweg), offene Fenster, Räume von Hand und Kamin – antippen führt hin.
- **Raumkacheln:** Raum-Symbol, Name, Ist groß mit „→ Soll“ (Soll in Heizungsfarbe, wenn der Raum zu kalt ist), Betriebsart mit Farbpunkt und nächstem Wechsel, darunter die Tagesleiste mit deutlicher Jetzt-Marke. Kleine Symbole für heizt, Ventil offen, Fenster offen, Kamin und von Hand. Antippen öffnet das Schnellmenü (Komfort/Eco, Temperatur, Dauer, Boost).
- „Raum anlegen“ als gestrichelte Kachel am Ende; Handy zweispaltig, Tablet drei bis vier Spalten.
- Lüften, Therme und Bericht bleiben vorerst im bisherigen Aufbau (mit den neuen Farben).

## 0.128.2 – 2026-11-30

### Minimal Control (Test)
- **Tabletmodus:** Raumkacheln wieder entfernt – rechts stehen nur die Modulkacheln, dieselben wie am Handy (Wachwerk, Heizwerk, Kraftwerk, Rollwerk, Lichtwerk, Beetwerk, Wartung, Termine).
- Die Kraftwerk-Kachel erscheint jetzt auch, wenn nur Hausverbrauch oder Batterie eingerichtet sind.

## 0.128.1 – 2026-11-30

### Minimal Control (Test)
- **Wachwerk zuerst:** Die Wachwerk-Kachel steht am Handy, am PC und im Tabletmodus als erste Kachel.
- **Tabletmodus:** rechts unter den Modulkacheln jetzt auch die Raumkacheln (nach Stockwerk) wie am Handy; die Seite scrollt, die linke Spalte bleibt stehen. Modulkacheln etwas kompakter, damit mehr auf den Bildschirm passt.
- **Tabletmodus, linke Spalte:** Uhrzeit und Datum mittig; die Wochenvorhersage entfällt (die Stundenvorhersage bleibt).

## 0.128.0 – 2026-11-30

### Minimal Control (Test)
- **Termine-Kachel** mit eigenem Logo im Modulstil (Haus mit Kalender, rosé): „Heute“/„Morgen“ mit „Müll · Restabfall“, sonst die Uhrzeit des nächsten Termins und sein Titel bzw. „frei“. Antippen öffnet die Termine.
- **Wetter in dezenten Farben:** Symbole je Wetterlage leicht getönt (Sonne gedecktes Gold, Regen Taubenblau, Wolken Grau …), Frost und Hitze in der Temperatur zart blau bzw. terrakotta, die Wetterkarte mit einem kaum sichtbaren Schimmer in der Farbe der Wetterlage.
- **Dezenter Hintergrund** statt reinem Schwarz bzw. Grau: drei sehr leichte Farbschleier (blau oben links, grün oben rechts, warm unten) – in Hell und Dunkel; Weihnachten unverändert.
- Schnellknopf „Lichter an“ im Kopf entfernt.

### Hinweise (Glocke)
- **„Gut zu wissen“ ist zugeklappt** und zeigt die Anzahl; antippen klappt auf. Beim nächsten Öffnen wieder zu.

## 0.127.0 – 2026-11-30

### Minimal Control (Test)
- **Wetter mit Stundenvorhersage statt Wetterkachel:** über „Bereiche“ eine Wetteranzeige – Temperatur, Wetterlage mit Höchst-/Tiefstwert, ein Satz zum Tag und die nächsten 12 Stunden (Symbol, Temperatur, Regenwahrscheinlichkeit ab 20 %). Antippen öffnet die Wetter-Details.
- **Warnsymbol bei amtlicher Warnung** (DWD/NINA) rechts in der Wetteranzeige, rot bei Unwetter, mit Zahl bei mehreren. Antippen zeigt die Warnung mit vollem Text.
- **Tabletmodus:** links wieder die Spalte wie im ersten Entwurf – große Uhr, Datum, Wetter mit Stundenvorhersage und Warnsymbol, 5 Tage, „Jetzt wichtig“ bzw. „Alles in Ordnung“; rechts die Modulkacheln.
- **Wartung mit eigenem Logo** im Stil der Module (Haus mit Schraubenschlüssel, grau).

## 0.126.0 – 2026-11-30

### Minimal Control (Test)
- **Wetterkachel** als erste Kachel bei „Bereiche“: Temperatur groß, Wetterlage und „Regen ab 14:00“ bzw. Höchst-/Tiefstwert; das Wetter-Symbol groß in der Ecke, Farbe nach Wetterlage. Antippen öffnet die Wetter-Details. Das Wetter oben im Kopf entfällt dafür.
- **Wartungskachel:** „3 fällig“, „2 bald“ oder „erledigt“ mit den nächsten Aufgaben; Farbe rot bei mehr als 14 Tagen überfällig, orange bei fällig. Antippen öffnet die Wartung.
- **Tabletmodus:** Die Startseite zeigt nur noch die Modulkacheln (Wetter, Werke, Wartung) – groß, vier je Zeile, ohne Kopf und Räume.

### Behoben
- **Weihnachten ließ sich am Tablet nicht abschalten:** Das Tablet hat ein eigenes Design (Dieses Tablet › Hell/Dunkel); die Auswahl unter Darstellung wirkte dort nicht. Jetzt steht das Design des Tablets unter Darstellung › Design direkt über der allgemeinen Auswahl („Wie unten“ übernimmt diese).

## 0.125.1 – 2026-11-30

### Geändert – Minimal Control (Test)
- **Modulkacheln ohne Namen:** Das Modul-Logo steht groß und angeschnitten in der Ecke oben rechts („Oversized Corner Icon“); darunter nur noch der Wert und eine Zeile. Der Name bleibt als Tooltip und für Screenreader.

## 0.125.0 – 2026-11-30

### Geändert – Minimal Control (Test)
- **Raum-Fenster live:** Licht und Rollläden zeigen ihren neuen Zustand sofort, ohne das Fenster neu zu öffnen.
- **Heizung direkt im Raum-Fenster:** Soll groß mit − / + (je 0,5 °C), Knöpfe „Komfort“ und „Eco“, „Zum Plan“ bei Hand-Betrieb, darunter der Tagesplan. Dauer, Boost und Kamin über „Dauer, Boost, Kamin …“.
- **Helligkeit direkt:** je dimmbarer Leuchte vier Stufen (Nacht · 30 · 70 · 100 %) in derselben Zeile.
- **Rollläden** mit kleinem Fenster-Symbol für die Stellung und der nächsten Fahrt mit Pfeil.
- Kein „Schließen“-Knopf mehr unten – Antippen daneben oder × oben schließt.
- **Bereiche vollständig:** Lichtwerk, Wachwerk und Beetwerk kommen zu Heizwerk, Kraftwerk und Rollwerk. Rollwerk klarer: „2 offen“, darunter „1 zu · 15:20 ↓“.
- **Räume nach Stockwerk** (Erdgeschoss, Obergeschoss, Außen …) in der Reihenfolge aus Lichtwerk › „Räume im Haus anordnen“; Räume nur mit Licht zeigen „aus“ bzw. „2 an“ statt „–“.
- **Geräte ohne Bereich** erscheinen nicht mehr als Raum „Ohne Raum“; ein Hinweis nennt, wie viele es sind.
- **Warnungen:** gleiche Meldungen zusammengefasst, und was schon im Sicherheits-Feld steht, zählt nicht noch einmal.
- **Tablet und breite Bildschirme:** links Uhr, Wetter und Status untereinander, rechts Bereiche und Räume – weniger Scrollen.
- **Kopfzeile schlanker:** auf der Startseite ohne doppeltes Wetter und Anwesenheit, ohne Versionszeile.
- Semantische Farben werden für Symbole und große Zahlen genutzt, kleiner Text bleibt in Schriftfarbe (Kontrast nach WCAG AA).

## 0.124.0 – 2026-11-30

### Neu – „Minimal Control“ zum Testen (ersetzt „Neues Layout“)
- **Einschalten:** Darstellung › Auf diesem Gerät › „Minimal Control (Test)“. Gilt je Gerät, am Handy und im Tabletmodus; ohne Haken bleibt alles wie bisher. Hell/Dunkel folgt weiter dem Design (Automatisch, Hell, Dunkel, Nach Sonnenstand); bei „Weihnachten“ bleiben dessen Farben.
- **Zentrale Farben (Design-Tokens):** ruhige Flächen für Hell (Hintergrund #F5F7FA, Kacheln weiß) und Dunkel (#101419, Kacheln #1B222B), Text, Trennlinien sowie feste Farben für Heizung, Kraftwerk, Rollwerk, aktiv, Warnung und Fehler – je in einer hellen und einer dunklen Fassung. Flache Karten mit einheitlicher Rundung, ohne Farbverläufe und Hintergrundmuster, kaum Schatten. Alle bestehenden Symbole bleiben.
- **Startseite:** oben Uhrzeit, Datum und Wetter, darunter Chips für Anwesenheit, Sicherheit, Lichter an und Warnungen. Dann **Bereiche** (Heizwerk, Kraftwerk, Rollwerk – je zwei bis drei Angaben) und **Räume** als Kacheln mit dem Raum-Symbol, Temperatur, Feuchte und kleinen Symbolen für heizt, Fenster offen, Licht an, Rollladen und von Hand. Handy zweispaltig, Tablet drei bis vier Spalten.
- **Raum-Fenster** (Antippen einer Raumkachel): nur, was der Raum hat – Heizung mit Tagesplan und Komfort/Eco/Temperatur, Lichter zum Schalten (Antippen des Namens: Helligkeit & Farbe), Rollläden mit ↑ ■ ↓ und nächster Fahrt, Szenen des Bereichs.
- Das Test-Layout aus 0.123.0 ist entfernt.

## 0.123.0 – 2026-11-30

### Neu – Neues Layout (Test), zuerst in Wachwerk
- **Zum Ausprobieren:** Darstellung › Auf diesem Gerät › „Neues Layout (Test)“. Gilt je Gerät, am Handy und im Tabletmodus; ohne Haken bleibt alles wie bisher. Design, Akzentfarbe, Weihnachten und Hell/Dunkel bzw. Sonnenstand gelten weiter.
- **Bausteine für alle Werke:**
  - **Statuskopf:** ein Symbol im Kreis und ein Satz – grün „Alles sicher“ mit ruhigem Puls, orange bei Hinweisen, rot und schneller Puls bei Alarm, Modulfarbe wenn etwas läuft.
  - **Aktions-Kacheln statt Schalter:** gefüllt = an, gestrichelt = aus. Antippen schaltet sofort (mit „Rückgängig“), lange drücken öffnet die Feineinstellung.
  - **Stufen statt Zahlenfeldern:** z. B. 15 · 30 · 60 Min. zum Antippen.
  - **Punktreihen statt Gerätelisten:** ein Punkt je Gerät – grün ok, orange blinkend Hinweis (Batterie, Tür offen), rot Alarm, grau nicht erreichbar.
  - Bewegung nur mit Bedeutung; „Bewegung reduzieren“ am Gerät stellt sie ab.
- **Wachwerk › Einstellungen** im neuen Layout: Statuskopf, „Jetzt wichtig“ nur bei Bedarf, Melder (Rauch, CO, Wasser als Punkte; Fluchtweg als Kacheln), Türen (Punkte, Melden nach 15/30/60 Min., Check beim Gehen), Wetter & Warnungen (Unwetter, Markisen, Rollläden, Mäher, Fenster; Vorwarnung 1/3/6 Std.), Alarm & Klingel. Am Tablet größere Kacheln, Karten zweispaltig.

## 0.122.1 – 2026-11-29

### Behoben – Rollwerk nach einem Neustart
- **Verpasste Fahrt wird nachgeholt:** Startete Home Assistant genau zur Schließ- oder Öffnungszeit neu, blieb der Rollladen bis zum nächsten Wechsel stehen – abends also offen bis zum Morgen. Jetzt ist „Nach Neustart: Verpasstes“ Standard (auch wer bisher „Nichts“ hatte, wird einmalig umgestellt – steht im Protokoll). Wollte Rollwerk vor dem Neustart etwas anderes als danach, fährt es nach – auch nach einem kurzen Neustart (bisher erst nach mehr als 2 Min. Ausfall). Im Protokoll steht „nach Neustart nachgeholt“.
- Rollwerk merkt sich seine Sollstellung jetzt auch, wenn es nichts fahren musste – so erkennt es eine verpasste Fahrt sicher.
- **Von Hand bleibt von Hand:** Eine Übersteuerung von Hand übersteht den Neustart (am selben Tag); gesperrte Fahrten werden nicht nachgeholt.

## 0.122.0 – 2026-11-29

### Geändert – Beetwerk › Einstellungen neu aufgeteilt
- **Jetzt wichtig** nur bei Handlungsbedarf: Mäher bzw. Bewässerung nicht gefunden oder nicht erreichbar, Mäher braucht Hilfe, Messer fällig, Verschleiß (Akku, Draht, WLAN, Feuchte), Boden wurde nach dem Gießen nicht feuchter, Zone ohne Ventil, kein Melder für „Garten frei“, alte Bewässerungs-Automation noch aktiv. Antippen öffnet die passende Stelle.
- **Gruppen nach Gerät:** **Mähroboter** (Mähplan, Mähpause, Garten frei & Igelschutz) · **Bewässerung** (Gießplan, Wasser & Rückmeldung, Zonen) · **Schutz & Saison** (Hitzepause, Saison, Wächter & Verschleiß – bisher eine Sammelzeile) · **Wartung** (Messer). Seite Garten und Protokoll als Links unten.
- **Werte rechts:** „12 Std./Woche“, „Regen · Nässe · +2“, „30 Min.“, „05:00 · 3 Zonen“, „4,50 €/m³“, „ab 30 °C“, „GTS 120/200“, „20 Min.“, „noch 6 Tage“.
- **Mähroboter als Karte** mit Bild im Zustand, Akku, Modell und Integration; mit Mähplan darunter die Woche als schmale Leisten (Antippen öffnet den Plan).
- **Zonen als Karten:** Bedarf, Bodenfeuchte, Ventile, Wasser dieser Saison in Litern und Euro, „im Gießplan“; Punkt bei fehlendem Ventil oder wenn Gießen nicht wirkt.
- **Mähplan-Fenster mit Reitern** Ziel · Wetter (Woche mit Regen, Nässe, Hitze, Igelschutz) · Zeitpläne am Gerät.
- **Bewässerungs-Fenster mit Reitern** Gießplan · Zonen · Übernahme (bisherige Automationen).
- Tablet und PC: Gruppen zweispaltig.

## 0.121.1 – 2026-11-29

### Geändert – Lichtwerk › Einstellungen
- **Leuchten mit Raum:** Unter „Jetzt wichtig“, in „gilt für“ der Profile und im Fenster einer Leuchte steht jetzt immer der Raum dahinter – z. B. „Fenster · Küche nicht erreichbar“ statt zweimal „Fenster nicht erreichbar“. Steckt der Raum schon im Namen, bleibt er weg.
- Eine nicht erreichbare Leuchte steht nur noch einmal unter „Jetzt wichtig“ (nicht zusätzlich als „schaltet nicht“).

## 0.121.0 – 2026-11-29

### Lichtwerk-Einstellungen neu geordnet
- **Jetzt wichtig** nur bei Handlungsbedarf: Leuchte nicht erreichbar oder schaltet nicht, Batterie/Funk schwach, Bewegungsmelder doppelt (Profil + CCU), alte Licht-Automation aktiv, unbenutztes Profil, Vorschläge aus dem Bericht.
- **Lichter als Karten nach Raum**: Lampe in echter Lichtfarbe, Zustand, Profil-Etikett, Symbole für Bewegungsmelder, HmIP-Verknüpfung, Leistung, kein Profil. „Profil für alle“ je Raum, „Licht hinzufügen“ und „Auswahl“.
- **Profile als Karten** mit Tagesbalken, Auslöser-Symbolen, „gilt für …“; unbenutzte grau; „Neues Profil“ am Ende.
- Gruppen **Anwesenheit** (Licht an, niemand zu Hause · Urlaub: Anwesenheit vortäuschen), **Sensoren** (Helligkeitssensor, Homematic-Verknüpfungen), **Übernahme** (bestehende Automationen, orange solange aktiv); Werte rechts. Bericht und Protokoll als Links.
- **Leuchten-Fenster mit Reitern** Leuchte · Profil · Gerät (Batterie, Funk, Bewegungsmelder, gelernte Ausschaltzeit, CCU-Verknüpfungen); Kopf mit Zustand und „Helligkeit & Farbe“.
- **Profil-Fenster**: „Gilt für“-Chips oben, Warnung bei doppelt schaltendem Bewegungsmelder.
- Tablet/PC: zweispaltig.

### Entfernt
- Das Zahnrad in der Navigation von Heizwerk, Rollwerk und Lichtwerk ist wieder weg.

## 0.120.0 – 2026-11-29

### Geändert – Rollwerk › Einstellungen neu aufgeteilt
- **Jetzt wichtig** oben, nur bei Handlungsbedarf: Rollladen nicht erreichbar, fährt langsamer, kalibrieren empfohlen, Automatik aus, **Tür ohne Aussperrschutz-Kontakt**, Profil unbenutzt. Antippen öffnet die passende Stelle.
- **Rollläden als Karten, nach Raum gruppiert:** Fenster mit Stellung, Stellung und Grund, Profil als Etikett, Symbole für Aussperrschutz, eigene Kontakte und Automatik aus; Punkt bei Hinweisen. „Rollladen hinzufügen“ am Ende, „Auswahl“ im Kopf statt der Zeile „Welche Rollläden?“.
- **Profile als Karten:** Tagesleiste von heute, Kurzfassung und „gilt für Wohnzimmer, Küche Tür“; unbenutzte grau mit „unbenutzt“; „Neues Profil“ am Ende.
- **Schutz:** Sturmschutz („ab 70 km/h“), **Aussperrschutz** (neu: Übersicht, welche Rollläden an Türen einen Kontakt haben – „1 von 1 Türen“), Verweis auf Wachwerk › Wetter-Schutz. **Wartung:** Kalibrierung, Nach Neustart – jeweils mit Wert rechts. Protokoll und „Aus Hauswerk“ als Links unten.
- **Rollladen-Fenster mit Reitern:** oben Grund und Zeiten, dann **Steuerung** (Automatik, Sturm, Profil mit Tagesleiste) · **Fenster & Raum** (Raum, Kontakte) · **Kalibrierung**.
- **Profil-Fenster:** oben „Gilt für“ mit den Rollläden (antippen öffnet sie); „Experte“ in der Reiterleiste.
- **Zahnrad in der Rollwerk-Leiste** öffnet die Einstellungen; **lange auf eine Rollladen-Kachel drücken** öffnet direkt dessen Fenster.
- Tablet und PC: Gruppen zweispaltig, Karten passen sich der Breite an.

## 0.119.0 – 2026-11-29

### Geändert – Heizwerk › Einstellungen neu aufgeteilt
- **Nach Fragen gruppiert** statt „Oft gebraucht“, „Heizen“ und „Feinheiten“: **Wann heizen** (Heizpläne, Vorheizen, Sommerpause, Lüften & Schimmelschutz) · **Wenn niemand da ist** (Abwesenheit & Urlaub, Auf dem Heimweg) · **Sparen** (Sonne mitrechnen, Wärmeanforderung, Fensterpause & Frostschutz) · **Anlage** (Therme & Heizkurve, Gaszähler; Entkalken, Boost, Kalibrierung mit „Experte“).
- **Werte rechts in jeder Zeile:** „2 Pläne“, „15/120 Min.“, „ab 16 °C“, „ab 65 %“, „17,0 °C“, „5 km“ bzw. „heizt gerade“, „−1,0 °C“, „Steilheit 1,2“ oder „+3,1 K fehlen“.
- **Jetzt wichtig** statt „Oft gebraucht“: nur, was gerade Handlungsbedarf hat – z. B. Batterie schwach, Heizkörper bleibt kalt, zweite Regelung, CCU-Verknüpfung fehlt, **Thermostat mit eigenem Wochenprogramm** („Auto“ am Thermostat). Antippen führt hin.
- **Auf dem Heimweg** und **Lüften & Schimmelschutz** sind eigene Zeilen.
- **Räume als Karten:** Komfort/Eco groß, jetzt Raumtemperatur und Betriebsart, Heizungsart und Plan, orangefarbener Punkt bei Hinweisen; „Raum anlegen“ immer am Ende. Auf Tablet und PC 3–4 Karten je Zeile, die Gruppen zweispaltig.
- **Raum-Dialog mit klaren Reitern:** Raum · Geräte · **Zeiten** (Komfort/Eco, Heizplan, Vorheizen, Auf dem Heimweg) · **Fenster & Lüften** (Fensterpause, Fenster ohne Kontakt, Nach dem Duschen, Lüften, Fenster zur Sonne) · Regelung.
- **Zahnrad in der Heizwerk-Leiste:** öffnet genau die passenden Einstellungen – Räume → Heizwerk-Einstellungen, Lüften → Lüften & Schimmelschutz, Therme → Therme & Heizkurve, Bericht → Gaszähler.

## 0.118.0 – 2026-11-29

### Geändert – Heizwerk › Auf dem Heimweg (wie „Proximity / Geo Fencing“)
- **Nähe-Geräte wählen:** Unter Heizwerk › Einstellungen › Abwesenheit & Urlaub › „Auf dem Heimweg“ die Geräte der Integration „Nähe“ (Proximity) antippen, z. B. „Proxi Jens“ und „Proxi Julia“ – mit Abstand und Richtung jetzt („4200 m · kommt näher“). Keins gewählt: die Entfernungs-Sensoren unter Anwesenheit.
- **Abstand frei in Metern** (0 = egal wie weit) statt fester Stufen, und **Dauer:** so viele Minuten muss jemand näher kommen, bevor geheizt wird (Standard 2 Min.) – kurze Ausreißer der Ortung starten die Heizung nicht.
- Heizt, sobald ein gewähltes Gerät „kommt näher“ (towards) im Abstand meldet; hält die Person an oder entfernt sich, gilt wieder „abwesend“. Die Einstellung zeigt, wenn gerade vorgeheizt wird.
- **Je Raum ausnehmbar:** Raum › Regelung › „Auf dem Heimweg vorheizen“ (z. B. Gästezimmer).
- Die Stufen aus 0.117.0 werden übernommen (z. B. „ab 10 km“ → 10 000 m).

## 0.117.0 – 2026-11-29

### Neu – Heizwerk › Auf dem Heimweg heizen
- **Heizung startet schon unterwegs:** Unter Heizwerk › Einstellungen › Abwesenheit & Urlaub › „Auf dem Heimweg“ wählbar: Aus, ab 5/10/20/30 km oder „Sobald unterwegs“. Kommt eine Person näher (Entfernungs-Sensor, z. B. Integration „Nähe“) und ist höchstens so weit weg, heizt Heizwerk nach Plan statt abgesenkt – die Räume sind beim Ankommen schon warm. Im Protokoll: „Auf dem Heimweg – Heizung startet · 8,0 km entfernt, kommt näher“.
- „Näher kommen“ heißt: Richtung „towards“ laut Integration „Nähe“, sonst ein in den letzten 15 Min. kleiner gewordener Abstand. Hält die Person unterwegs an, gilt nach 15 Min. wieder „abwesend“. Nicht im Urlaub. Die bisherige Grenze „Näher als … m = schon zu Hause“ (für alle Module) bleibt unverändert.

## 0.116.1 – 2026-11-29

### Behoben (Heizwerk)
- **Nach der Heimkehr standen alle Räume auf „Von Hand“** – mit der Abwesend-Temperatur (z. B. „Von Hand: 19,0 °C · am Thermostat gedreht“). Ursache: Hauswerk schickt beim Heimkommen allen Thermostaten den Komfortwert. Homematic zeigt den neuen Wert sofort „vorläufig“ an. Verzögert die CCU den Befehl (Funk-Auslastung, viele Befehle gleichzeitig), melden die Thermostate eine Minute später noch einmal den alten Wert – Hauswerk hielt das für ein Drehen am Thermostat und hielt dann die Abwesend-Temperatur fest.
- Jetzt gilt: Meldet ein Thermostat bis 15 Min. nach einem Befehl wieder den Wert von vorher, ist das eine verzögerte Rückmeldung – kein „von Hand“. Hauswerk sendet den Wert erneut; im Protokoll steht „… meldet noch den alten Sollwert“. Echtes Drehen am Thermostat (ein anderer Wert) zählt weiter als von Hand.

## 0.116.0 – 2026-11-29

### Neu – Rollwerk › Kalibrierung
- **Im Fenster jedes Rollladens** (Zahnrad): Fahrzeit ab und auf – von Rollwerk gemessen und, bei Homematic IP (HmIP-BROLL u. a.), wie im Aktor gespeichert –, wann er zuletzt eine Endlage erreicht hat, wie viele Teilfahrten seitdem, ob die Endlagen-Erkennung am Motorstrom an ist.
- **Referenzfahrt am Aktor einstellen** (Homematic IP): nach 5 … 100 Fahrten fährt der Aktor von selbst einmal ganz durch und gleicht die Stellung ab – auch ohne Home Assistant. Wird am Aktor gespeichert (über „Homematic(IP) Local“), steht im Protokoll.
- **Jetzt kalibrieren:** ganz zu, ganz auf und zurück auf die Stellung davor – nicht bei offener Tür oder Sturm. Solange steht „kalibriert“ an der Kachel, die Automatik wartet.
- **Automatisch** (Rollwerk › Einstellungen › Kalibrierung): wenn niemand zu Hause ist (10–17 Uhr) oder zu einer Uhrzeit – für Rollläden, die seit 7 Tagen keine Endlage erreicht haben oder 20 Teilfahrten hinter sich haben (beides einstellbar). Ein Rollladen nach dem anderen. Standard: aus.
- **Motor wird langsamer:** Braucht ein Rollladen mindestens 20 % (und 3 s) länger als anfangs, erscheint „fährt langsamer“ an der Kachel und unter der Glocke – Gurt, Lager oder Behang prüfen. Gemessen wird jede Fahrt über mindestens die halbe Höhe.

## 0.115.3 – 2026-11-29

### Geändert – Handy
- **Punkt an „Mehr“ nachvollziehbar:** Im Fenster „Mehr“ trägt jetzt die Kachel, die den Punkt auslöst, denselben orangefarbenen Punkt, ist farbig umrandet und nennt den Grund in Orange – z. B. „Wartung · 2 fällig“ oder ein Modul mit offenen Fenstern.

## 0.115.2 – 2026-11-29

### Geändert – Handy
- **Keine Anwesenheit mehr in der Kopfzeile am Handy** – mehr Platz für Titel, Wetter, Suche und Glocke. Wer zu Hause ist, zeigt das Widget „Anwesenheit“ auf der Startseite. Auf PC und Tablet bleibt die Anzeige oben rechts.

## 0.115.1 – 2026-11-29

### Geändert – iPhone und iPad
- **Statusleiste in der Farbe der Kopfzeile statt weiß:** Solange Hauswerk offen ist, färbt die Home-Assistant-App den Bereich hinter Uhrzeit, Netz und Akku wie die Kopfzeile von Hauswerk (Weihnachten: Kerzenrot, sonst der Farbton der Kopfzeile in Hell bzw. Dunkel). In Safari gilt dasselbe über die Seitenfarbe. Beim Wechsel in eine andere Seite von Home Assistant kommen dessen Farben zurück.

## 0.115.0 – 2026-11-29

### Neu – Heizwerk › Benötigter Vorlauf
- **Wie viel Vorlauf jeder Raum braucht:** Ist das Ventil in der Komfortzeit lange ganz offen (Heizkörper 1 Std., Fußbodenheizung 3 Std.) und ändert sich der Raum kaum noch, merkt sich Heizwerk alle 15 Min. außen, Raum, Soll sowie Vor- und Rücklauf. Daraus folgt die Wassertemperatur, mit der der Raum sein Soll erreichen würde – Heizkörpergröße und Wärmeverlust muss man dafür nicht kennen (Verlust ∝ Raum − außen, Heizkörper ∝ (Wasser − Raum)^1,3, Fußboden ^1,1). Ohne Lüften, Sonne und Kamin.
- **Heizwerk › Therme:** neue Karte „Benötigter Vorlauf“ – je Raum „+3,1 K fehlen“ bzw. „reicht“, dazu nötig bei −10/0/10 °C außen; die Punkte stehen lila im Heizkurven-Diagramm.
- **Heizkurve begleiten:** Fehlt einem Heizkörper-Raum sicher Vorlauf (ab 8 Messpunkten an 2 Tagen), errechnet Heizwerk die Steilheit daraus (z. B. 1,2 → 1,35, höchstens +0,3) statt pauschal 0,1. Fehlt nur einem Raum viel, kommt der Hinweis, lieber dort anzusetzen (Entlüften, Abgleich, größerer Heizkörper).
- **Bericht:** Raumbericht mit Abschnitt „Benötigter Vorlauf“, die Raumliste nennt den Fehlbetrag. Fußbodenheizung wird hinter dem Mischer bewertet und verstellt die Heizkurve der Therme nicht.
- Messpunkte werden ab jetzt gesammelt – aussagekräftig nach einigen kalten Tagen.

## 0.114.0 – 2026-11-28

Berichte aufgeräumt – Heizwerk, Kraftwerk und Lichtwerk.

- **Das Wichtigste** ganz oben: höchstens vier Punkte mit Handlungsbedarf, ein Tipp springt zur passenden Karte. Ohne Handlungsbedarf: „Alles im grünen Bereich“.
- **Unterreiter** statt einer langen Liste – Heizwerk: Überblick · Räume · Energie & Kosten · Geräte; Kraftwerk: Überblick · Monat · Jahr · Geld · Geräte; Lichtwerk: Überblick · Leuchten. Reiter mit Handlungsbedarf zeigen eine Zahl.
- **Ein Zeitraum je Seite**: eine Leiste (7/14/30 Tage bzw. Heute bis 12 Monate), im Kraftwerk für Monat und Geld ‹ Monat ›.
- **Einheitliche Karten**: Titel und Kernaussage im Kopf, einklappbar. Offen sind nur Karten mit Handlungsbedarf; auf- und zuklappen merkt sich jedes Gerät. Erklärungen stehen hinter ⓘ.
- **Heizwerk › Räume**: eine Liste mit Ampel, Urteil, Anteil an der Wärme und Pünktlichkeit. Ein Tipp öffnet den Raumbericht mit Heizleistung, Ventil über den Tag, Lüften und Vorheizen. Ersetzt „Räume im Vergleich“, „Anteil je Raum“, „Pünktlich warm“, „Lüften · 7 Tage“, die Heizleistungs-Karten und die Ventil-Wärmekarte.
- **Heizwerk › Energie & Kosten**: eine Karte mit dem Verbrauch als großer Zahl, Verbrauch nach Wetter, Vorjahr und „Was das Absenken bringt“.
- **Kraftwerk**: Überblick schlank (Kennzahlen und Balken). Kosten, Abschlag und Sparschwein unter „Geld“, Grundlast und Standby unter „Geräte“.
- **Lichtwerk**: Vorschläge zuerst, Leuchten nach Brenndauer sortiert mit Balken.
- **Tablet**: Berichte als Kacheln in zwei Spalten, Details im Pop-up.

## 0.113.0 – 2026-11-28

### Neu – Beetwerk › Grünlandtemperatursumme
- **Wann der Rasen wieder wächst:** Ab 1. Januar summiert Beetwerk die positiven Tagesmittel der Außentemperatur – im Januar zur Hälfte, im Februar zu drei Vierteln (aus der Statistik des Außenfühlers unter Hauswerk › Wetter). Ab **200 °C** beginnt die Vegetation: Zeit für die erste Düngung und den Saisonstart des Mähroboters.
- **Karte auf der Seite Garten:** Summe jetzt, Vegetationsbeginn („am 9. März“) bzw. „noch 75 °C – voraussichtlich um den 12. März“ (aus Stunden-Vorhersage und Zuwachs der letzten Tage), das Vorjahr zum Vergleich und die Kurve Januar–Mai gegen das Vorjahr.
- **Nachricht bei 200 °C** – einmal im Jahr: „Vegetationsbeginn – der Rasen wächst“ (Benachrichtigungen › Beetwerk › Mähroboter-Pflege; abschaltbar unter Beetwerk › Hitze, Saison & Wächter).
- **Wartung:** „Rasen düngen (Frühjahr)“ wird fällig, sobald die Summe 200 °C erreicht – vorher steht das voraussichtliche Datum da. Für jede Aufgabe wählbar unter Wann › „Nach Grünlandtemperatursumme“.

## 0.112.0 – 2026-11-28

### Neu – Heizwerk
- **Sonne mitrechnen:** Scheint laut Stunden-Vorhersage in den nächsten 3 Stunden die Sonne aufs Fenster eines Raums, heizt Heizwerk ihn bei Komfort und beim Vorheizen um 1 °C weniger auf (teils bewölkt: ½ °C) – die Sonne holt den Rest. Nur, wenn der Raum schon fast warm ist, nie unter Eco. Die Himmelsrichtung kommt aus den Rollwerk-Profilen der Rollläden im Raum oder je Raum unter Lüften „Fenster zur Sonne“. Sonnensymbol an der Raumkachel; einstellbar unter Heizwerk › Einstellungen › Sonne mitrechnen (aus, 0,5–2 °C).
- **Heizkurve begleiten** (Heizwerk › Therme): konkreter Vorschlag aus dem Bericht › Heizleistung – „Steilheit 1,2 → 1,1“, wenn alle Räume warm werden und Reserve haben; „→ 1,3“, wenn ein Raum zu knapp ist; sonst „so lassen“. Ein Tipp stellt die Heizkurve an der Therme (myVaillant) und startet einen Test: Heizwerk merkt sich, wie oft jeder Raum vorher warm genug war, und meldet sich nach 7 Tagen mit dem Ergebnis – „passt, übernehmen“ oder „Bad wird seltener warm – zurück auf 1,2?“. Neuer Anlass „Heizkurve: Test beendet“.
- **Ersparnis in Euro** (Bericht): „Was das Absenken bringt“ in € und € je Woche (Preis aus dem Energie-Dashboard bzw. Gaspreis unter Gaszähler), mit „Sonne mitgerechnet“ als eigenem Posten; Kosten je Raum auch ohne Kosten-Zähler; **Vorjahresvergleich**: gleicher Zeitraum im Vorjahr, wetterbereinigt über den Verbrauch je Gradtag – „8 % sparsamer als im Vorjahr – ca. 42 € in 14 Tagen“.

### Neu – Kraftwerk
- **Jahresbilanz** (Bericht): erzeugt, verbraucht, autark, selbst genutzt und Vorteil durch Solar bis heute – mit Vergleich zum gleichen Zeitraum im Vorjahr, Solar je Monat gegen das Vorjahr und Hochrechnung bis Jahresende (Rest wie im Vorjahr, angepasst; ohne Vorjahr nach der typischen Verteilung).

### Neu – Beetwerk
- **Bewässerung mit Rückmeldung:** 2 Std. nach dem Gießen prüft Beetwerk, ob die Bodenfeuchte der Zone gestiegen ist. Wenn kaum: Hinweis „Boden wurde nicht feuchter – Leck, verstopfte Düse oder Ventil prüfen“ auf der Seite Garten und als Aufgabe „Bewässerung prüfen“ in der Wartung. Bodenfeuchte je Zone wählbar (bei einer Zone automatisch).
- **Wasserverbrauch und Kosten** je Zone: 7 Tage und Saison (ab März) in Litern bzw. m³ und Euro – aus Durchfluss (Smart Irrigation oder selbst eingetragen) × Gießzeit; Wasserpreis einstellbar (Standard 4,50 €/m³).

### Neu – Wartung: Gartenjahr
- **Vorlagen mit Wetterbezug:** Rasen düngen (Frühjahr, Sommer, Herbst), Vertikutieren, Rasen nachsäen, Obstbäume und Rosen schneiden, Hecke, Beete mulchen, Laub, Kübelpflanzen raus und ins Winterquartier.
- Jede zeigt, ob das Wetter gerade passt – „Gute Zeit: Regen ab Mo 14 Uhr wäscht den Dünger ein“, „Noch zu kühl – ab etwa 10 °C“, „Frost erwartet – noch warten“ – auch in der Nachricht. **Kübelpflanzen ins Winterquartier** wird sofort fällig, sobald Frost in Sicht ist.

## 0.111.0 – 2026-11-28

### Schneller – nach den ersten Messwerten (System › Leistung)
- **Tablet zeichnet weniger:**
  - Im Bildschirmschoner und wenn die Seite im Hintergrund ist, zeichnet das Panel nichts – beim Aufwachen einmal nachgeholt.
  - Kopfzeile, Modul-Leiste und Unterleisten werden nur noch neu aufgebaut, wenn sich ihr Inhalt ändert (bisher bei jeder Meldung samt aller Symbole).
  - Die Seiten erkannten „unverändert“ nie, weil die Modul-Logos bei jedem Zeichnen neue Kennungen bekamen – jetzt bleibt eine unveränderte Seite wirklich unangetastet.
  - Die Startseite am Tablet folgt Werten aus Home Assistant höchstens alle 10 s (bisher 3 s).
- **Server rechnet weniger:** Die Wartungsliste wird nur noch einmal je Durchgang berechnet und kurz wiederverwendet (bisher mehrmals je Minute und bei jeder Meldung – u. a. über alle Batterie-Melder und Geräte).
- **Urlaubskalender** wird alle 15 statt 5 Min. abgefragt. Kalender und Vorhersage sind unter Leistung jetzt einzeln aufgeführt („Hauswerk · jede Minute“ bestand fast nur aus dem Warten auf den Kalender – das bremst nichts, verfälschte aber die Anzeige).

## 0.110.2 – 2026-11-28

### Geändert – Wartung
- **Später erst auf Wunsch:** Im Tabletmodus stehen nur „Fällig“ und „Demnächst“ (30 Tage); alles Weitere – spätere Aufgaben und was aus den Geräten nicht bald fällig ist – erscheint erst mit „Später und aus den Geräten anzeigen“. Auf Handy und PC ist „Alle weiteren Aufgaben“ immer zugeklappt.

## 0.110.1 – 2026-11-28

### Geändert – Wartung im Tabletmodus lesbar
- **Große Kacheln statt schmaler Listen:** je Aufgabe eine Kachel mit Name groß (19 px), darunter Gerät bzw. Raum, eine Zeile mit dem Stand („2× AAA · fast leer“, „seit 35 Std. überfällig“) und großen Knöpfen (Erledigt, Zurücksetzen, Gewechselt, 1 Woche, Anrufen). Wann es fällig ist, steht als farbiges Schild rechts oben; die Farbe des Zustands zeigt der Rand links.
- Abschnitte Fällig, Demnächst und „Später und aus den Geräten“ über die ganze Breite; die Seite scrollt statt zu blättern.
- **Mehr Kontrast überall:** Texte stehen in der Schriftfarbe statt in Orange auf farbigem Grund – auch auf Handy und PC.

## 0.110.0 – 2026-11-28

### Neu – Leistung messen (Einstellungen › System › Leistung)
- **Server:** je Messpunkt der letzten 15 Minuten, wie oft er läuft (je Minute), wie lange er braucht (Ø, 95 %, Höchstwert) – Berechnen von Heizwerk, Rollwerk und Lichtwerk, die Minuten-Durchläufe aller Module, Zustandsänderungen, das Zusammenstellen des Status je Modul (Hausdienste, Wachwerk, Beetwerk, Kraftwerk …), Geräte durchsuchen, Fertigerkennung. Dazu die Größe der Meldungen ans Panel und der **Verzug der Ereignisschleife** von Home Assistant (wie ausgelastet HA insgesamt ist).
- **Jedes Gerät:** Ladezeit des Panels (aus dem Zwischenspeicher oder neu), Zeit bis zur ersten Seite, Zeichnen je Seite, Kopf und Fenster, Meldungen je Minute und ihre Größe, lange Aufgaben im Browser, Speicher und Anzahl der Elemente. Jedes Gerät schickt seine Werte jede Minute – so sind die Werte des Wand-Tablets auch am Handy zu sehen.
- **Entität „Hauswerk Leistung“** (Diagnose): Rechenlast von Hauswerk in %, alle Einzelwerte als Attribute (werden nicht aufgezeichnet). Auch in der Diagnose-Datei.
- „Kopieren“ legt alle Werte als Text in die Zwischenablage, „Zurücksetzen“ beginnt neu.
- Die Messung selbst verändert nichts am Verhalten und kostet kaum Rechenzeit.

## 0.109.0 – 2026-11-28

### Neu – Wartung aus den Geräten
- **Hauswerk durchsucht Home Assistant** (alle 10 Min.) nach Verschleißteilen und Verbrauchsmaterial in den Geräten und legt je Gerät und Teil eine Aufgabe an:
  - **Saugroboter** (z. B. Roborock): Restzeit von Haupt- und Seitenbürste, Filter, Sensoren, Wischtuch – „Robiboter: Filter · seit 35 Std. überfällig“.
  - **Mähroboter:** Messerqualität bzw. Restzeit, dazu die Betriebsstunden der Messer.
  - **Geschirrspüler, Kaffeemaschine, Luftreiniger …:** Salz, Klarspüler, Entkalken, Filter, Staubbeutel.
  - **Batterien je Gerät:** „Batterie fast leer“ (Battery Notes) bzw. Ladestand unter der Grenze – mit Batterie-Typ, z. B. „Batterie wechseln: S_Klingeltaster · 2× AAA“. Handys, Tablets, Akku-Geräte (Saug-/Mähroboter) und Stromspeicher sind ausgenommen.
- **Erledigt setzt im Gerät zurück:** Gibt es einen Knopf (z. B. „Messer zurücksetzen“, „Batterie ersetzt“ von Battery Notes), drückt Hauswerk ihn. Ohne Knopf (z. B. Roborock – dort in der App zurücksetzen) bleibt die Aufgabe ausgeblendet, bis das Gerät den neuen Wert meldet.
- **Prognose:** Aus dem Verlauf der Restzeit schätzt Hauswerk, wann es so weit ist („noch 130 Std. · etwa in 12 Tagen“); Teile, die in 30 Tagen fällig werden, stehen unter „Demnächst“, alle übrigen unter „Aus den Geräten“ mit Balken.
- Fällige Geräte-Wartung kommt als „Wartung fällig“ mit Knopf „Erledigt“.
- **Einstellbar** unter Wartung › Zahnrad: an/aus, fällig ab 5–25 % bzw. ab einer Restzeit, was gefunden wurde, ausgeblendete Funde wieder anzeigen. Einzelne Funde lassen sich in der Zeile ausblenden (Auge).

## 0.108.1 – 2026-11-28

### Geändert – Tablet-Startseite
- **Kachel „Wartung“ statt „Anwesenheit“:** zeigt, wie viele Aufgaben fällig sind (bzw. in den nächsten 14 Tagen anstehen) und welche – rot bei mehr als 14 Tagen überfällig, orange bei fällig, türkis wenn bald etwas ansteht, grün wenn alles erledigt ist. Antippen öffnet den Bereich Wartung. Die Anwesenheit steht oben in der Kopfzeile.

## 0.108.0 – 2026-11-28

### Neu – Wartung ausgebaut
- **Nach Saison:** Aufgaben nur in bestimmten Monaten, z. B. „Gartenwasser abstellen“ (Okt–Nov), „Bewässerung in Betrieb nehmen“ (April), „Dachrinne reinigen“ (November) – fällig zu Beginn der Saison, einmal je Saison. Mit Intervall: frühestens nach dem Intervall, aber nur in der Saison.
- **Nach Nutzung:** fällig nach Durchläufen eines Geräts der Fertigerkennung (z. B. Waschmaschine reinigen nach 30 Wäschen), nach Betriebsstunden (z. B. Lüftungsfilter nach 2000 Std. Lüftung an) oder nach einem Zähler (z. B. Mähermesser nach 300 Betriebsstunden). Die Zeile zeigt „24 von 30 Durchläufe“ und schätzt, wann es so weit ist.
- **Aus Meldungen abgeleitet:** „Heizkörper bleibt kalt“ wird zur Aufgabe „Heizkörper entlüften: Bad“, „Kühlschrank braucht mehr Strom“ zu „abtauen, Dichtung prüfen“ – bis quittiert.
- **Zuständige Person:** Die Erinnerung geht dann nur an das Handy dieser Person (Home-Assistant-App).
- **Gerätedaten:** Modell, Kaufdatum, Garantie bis, Ersatzteil/Nummer und Link zur Anleitung. 30 Tage vor Ende der Garantie erscheint ein Hinweis.
- **Fachbetrieb und Termin:** Firma und Telefon; rechtzeitig vor der Fälligkeit (2 Wochen bis 3 Monate) „Termin vereinbaren“ mit Anruf-Knopf. Der Termin steht an der Aufgabe, kommt auf Wunsch einmal in einen Kalender (Wartung › Zahnrad) und am Tag gibt es eine Erinnerung.
- **Beim Erledigen:** optional Notiz, Kosten, Messwert (z. B. Anlagendruck in bar oder Zählerstand – frühere Werte werden angezeigt) und ein Foto (wird verkleinert gespeichert, die letzten 40). Alles steht im Verlauf.
- **Kosten:** je Jahr und je Aufgabe im laufenden Jahr.
- **In Home Assistant:** Aufgabenliste „Hauswerk Wartung“ (`todo.hauswerk_wartung`) mit allem, was in 30 Tagen fällig ist – abhaken = erledigt, neue Einträge werden einmalige Aufgaben, auch per Assist. Kalender „Hauswerk Wartung“ (`calendar.hauswerk_wartung`) mit allen Fälligkeiten und Terminen.
- **Neue Vorlagen:** Schornsteinfeger, Zähler ablesen (Wasser, Gas, Strom), Anlagendruck prüfen, Mähroboter einwintern, Regentonne entleeren, Klimagerät reinigen u. a.

## 0.107.0 – 2026-11-28

### Neu: Wartung im Haus
- Eigener Bereich „Wartung“ (Seite, Start-Widget, Kachel unter „Mehr“, Link aus der Glocke): alle Aufgaben nach Fälligkeit – überfällig, bald fällig, später.
- Aufgaben mit einem Tipp quittieren, um eine Woche verschieben, Raum und Notiz hinterlegen; Verlauf der letzten Erledigungen.
- Neue Vorlagen (u. a. Rauchmelder testen, Filter wechseln, Dachrinne, Heizung entlüften).
- Automatische Aufgaben: Verschleißteile aus Beetwerk und schwache Batterien der Heizwerk-Thermostate (mit Raum) – quittierbar.

### Kopfzeile: Anwesenheit
- Oben rechts zeigen Bilder bzw. Anfangsbuchstaben, wer zu Hause ist (grüner Punkt) und wer unterwegs; dazu Urlaub/Abwesend sowie Gäste, Party und Eco. Antippen öffnet die Anwesenheitsauswahl.
- Auf dem Handy kompakt als Zähler. Abschaltbar unter Darstellung.

## 0.106.2 – 2026-11-28

### Behoben (Kraftwerk › Stromfresser)
- **Falsche Meldung „Waschmaschine braucht mehr Strom … 98 kWh am Tag (+8093 %)“:** Messsteckdosen melden ihren Zähler oft in Wh – die Werte wurden als kWh gelesen. Jetzt rechnet der Wächter immer in kWh (auch Grundlast und Akku).
- **Nur noch Dauerläufer:** Geräte, die nur bei Bedarf laufen (Waschmaschine, Trockner, Spülmaschine …), schwanken von Tag zu Tag stark – ein Anstieg heißt dort nur, dass mehr gewaschen wurde. Gemeldet werden nur Geräte mit gleichmäßigem Tagesverbrauch (Kühlschrank, Gefriertruhe, Router, Pumpe …). Der Tipp „Dichtung, Eis …“ steht nur noch bei Kühl- und Gefriergeräten.
- Die falsche Meldung verschwindet bei der nächsten Prüfung (etwa 3 Min. nach dem Update).

## 0.106.1 – 2026-11-27

### Geändert – Heizwerk › Lüften im Tabletmodus
- **Alle Räume auf einer Seite:** flachere Kacheln zu dritt bzw. viert (ab 7 Räumen) statt großer Wand-Kacheln auf zwei Seiten; die Seite scrollt bei Bedarf, statt zu blättern.
- **Kachel:** Raum, Feuchte groß mit Wasser in g/m³, Aussage in der Farbe des Zustands und eine Zeile darunter – beim Lüften Ring und Restzeit, sonst der Grund bzw. „zuletzt vor 3 Std.“. Räume ohne Bedarf zurückhaltend, „jetzt lüften“ kräftig.
- **Kopfkarte in einer Zeile:** Titel, beste Lüftzeiten rechts daneben, darunter die 24-Stunden-Leiste schmal (Legende unter ⓘ).
- **Kein Widerspruch mehr:** Statt „Alles gut – nirgends lüften nötig“ bei Räumen mit „Bald lüften“ steht „Gerade nichts zu tun · 2 Räume bald lüften“ (orange). Ab 3 Räumen heißt es „4 Räume jetzt lüften“ statt einer langen Namensliste.

## 0.106.0 – 2026-11-27

### Neu – Kraftwerk
- **Stromfresser erkennen:** Braucht ein Gerät aus dem Energie-Dashboard („Einzelne Geräte“) in den letzten 5 Tagen deutlich mehr als sonst (+30 %, mind. 0,15 kWh am Tag), kommt z. B. „Kühlschrank braucht mehr Strom – seit 5 Tagen 1,3 kWh am Tag statt 0,8 kWh (+62 %)“. Ebenso **„Grundlast gestiegen“**, wenn der Verbrauch nachts (1–5 Uhr) deutlich über dem der Wochen davor liegt. Täglich um 7:40 Uhr geprüft.
- **Standby je Gerät** (Bericht): niedrigste übliche Leistung jeder Messsteckdose bzw. jedes Geräts aus dem Energie-Dashboard über 7 Tage, mit Kosten im Jahr – z. B. „Fernseher 8 W – ca. 22 € im Jahr“; unterscheidet Ruhezustand und Dauerläufer (Kühlschrank, Router).
- **Abschlag prüfen** (Bericht): Kosten seit Beginn des Abrechnungsjahrs (Netzbezug − Einspeisung, auf Wunsch + Grundpreis), der Rest mit den Vorjahresmonaten hochgerechnet – „Guthaben ca. 120 €“ bzw. „Nachzahlung ca. …“, mit Monatsbalken und Abschlag-Linie. Abschlag, Beginn und Grundpreis unter Kraftwerk › Einstellungen › Abschlag.
- **Tablet-Wand:** großer Energiefluss, daneben in einem Satz, was gerade gilt („1,7 kW Überschuss – jetzt ist eine gute Zeit für Waschmaschine, Trockner“), heute Autarkie und selbst genutzt als Ringe, Solar-Prognose und Auffälliges.
- **Störungen melden:** Solar liefert trotz Sonne nichts bzw. der Wechselrichter meldet sich nicht (je 30 Min.), Akku wird an Tagen mit Einspeisung nicht mehr voll, Stromzähler sendet seit 30 Min. keinen Wert.
- Alles erscheint oben unter Kraftwerk › Energiefluss („Auffällig“), unter der Glocke und als Nachricht – neuer Anlass „Auffälliger Stromverbrauch & Störungen“ unter Benachrichtigungen › Kraftwerk (Knopf „Gesehen“).

## 0.105.0 – 2026-11-27

### Geändert – Handy
- **Anwesenheit in einer Zeile:** Das Widget zeigt nur noch „Zu Hause · Jens · Julia (460 m)“ mit dem Modus-Symbol und aktiven Schaltern (Gäste, Party, Eco). Antippen öffnet die Auswahl mit Zu Hause / Abwesend / Urlaub, Gäste / Party / Eco und den Personen; das Zahnrad führt zu den Einstellungen.
- **Untere Leiste entlastet:** Start, die vier Module, die du auf diesem Gerät am häufigsten öffnest (das gerade offene ist immer dabei), und **Mehr** – dort die übrigen Module, Einstellungen und Protokoll. Keine abgeschnittenen Namen mehr.
- **Nach unten ziehen zum Aktualisieren:** ganz oben auf einer Seite nach unten ziehen lädt alle Werte neu.
- **Scroll-Position bleibt:** Beim Zurückkehren in die App (oder nach dem Neuladen, bis 30 Min.) steht die Seite wieder dort, wo du warst.

## 0.104.0 – 2026-11-27

### Neu – Wachwerk › Wetter-Schutz
- **Bei amtlicher Unwetterwarnung** (NINA, DWD – Sturm/Orkan ab Stufe 2, Gewitter, Hagel, Starkregen):
  - **Markisen fahren ein** (Geräteklasse „Markise“ bzw. „Markise“ im Namen oder selbst gewählt),
  - **Rollläden auf Sturmstellung** bei Sturm- bzw. Orkanwarnung – der Rollwerk-Sturmschutz greift schon mit der Warnung, nicht erst bei Böen über der Sturmgrenze; endet 30 Min. nach der Warnung,
  - **Mähroboter in die Station** (Beetwerk-Pause „Unwetterwarnung“, danach mäht er weiter wie nach Regen),
  - eine Nachricht „Unwetterschutz: STURMBÖEN – Markisen eingefahren · Rollläden auf Sturmstellung · Mäher fährt in die Station · noch offen: …“.
- **Offene Fenster vor dem Unwetter:** Kommt laut Stunden-Vorhersage Gewitter oder Sturmböen über der Sturmgrenze (Standard: in den nächsten 3 Std.) oder gilt eine Warnung, meldet Wachwerk offene Fenster aus Heizwerk – z. B. „Gewitter ab 18:00 Uhr – 2 Fenster offen“ mit „In 30 Min.“ und „Gesehen“.
- **DWD-Warnungen** (Sensor „Aktuelle Warnstufe“ der Integration „Deutscher Wetterdienst – Warnungen“) werden jetzt automatisch als Warnquelle erkannt.
- Alles einstellbar unter Wachwerk › Einstellungen › Wetter-Schutz; die Seite Wachwerk zeigt „Unwetterschutz aktiv“ bzw. die Vorhersage.

## 0.103.0 – 2026-11-27

### Geändert – Heizwerk › Bericht › Heizleistung: Fußbodenheizung und Mischbetrieb richtig bewertet
- **Fußbodenheizung nach Einschaltdauer:** Der Stellantrieb kennt nur auf/zu – „Ventil ganz auf“ wurde bisher wie bei einem voll aufgedrehten Heizkörper gewertet und konnte „Zu schwach“ auslösen. Jetzt zählt, wie lange der Stellantrieb in der Komfortzeit an war („Fußbodenheizung an 60 % der Komfortzeit“); am Limit erst ab 80–85 %.
- **Mischbetrieb (Fußbodenheizung + Zusatz-Heizkörper):** neue Kennzahl „Zusatz half“ – Anteil der Komfortzeit, getrennt nach Frost und mild – mit eigenen Aussagen: „Fußbodenheizung reicht allein“, „Zusatz-Heizkörper hilft nur bei Frost“ (so gedacht) oder „Zusatz-Heizkörper oft nötig – auch an milden Tagen“ (Vorlauf/Heizkurve des Fußbodenheizkreises anheben, Abgleich und Stellantrieb prüfen; Urteil dann „Knapp“).
- **Kein falsches „Thermostat prüfen“ mehr im Mischbetrieb:** Die Zusatz-Heizkörper sind absichtlich zu – ohne Werte vom Stellantrieb der Fußbodenheizung heißt es jetzt „Wird nicht warm genug“ mit dem Tipp, den Stellantrieb einzutragen.
- **Aufheizen im Mischraum** ist als „mit Zusatz“ gekennzeichnet; „Heizt schnell auf“ entfällt dort. Die Raumkarte zeigt „Fußbodenheizung + Zusatz“.
- Die neuen Werte werden ab jetzt gesammelt – aussagekräftig nach einigen Tagen.

## 0.102.1 – 2026-11-27

### Geändert – Lichtwerk im Tabletmodus
- **Kleinere Licht-Kacheln:** Eingeschaltete Lichter stehen in flacheren Kacheln (etwa halb so hoch) zu dritt bzw. viert nebeneinander, mit kleinerer Lampe, Helligkeit in % und dezenterem Schein. Bei Leuchten, die nur an/aus können, entfällt das große „an“. Die Stimmungs-Knöpfe sind etwas kleiner.

## 0.102.0 – 2026-11-27

### Geändert – Lichtwerk im Tabletmodus
- **Zeitleiste lesbar:** schmale Leiste mit Punkten (jetzt, Schaltungen, Sonnenunter-/aufgang, Uhrzeiten alle 3 Std.) und darunter die nächsten Schaltungen als Knöpfe – z. B. „16:10 an · 7 Lichter“, „23:00–00:00 aus · MP3 Gong, Flur OG“. Schaltungen binnen 20 Min. werden zusammengefasst, nichts überlappt mehr. Antippen öffnet die Leuchte, den Raum bzw. die Liste der Lichter.
- **Haus-Bild nach Stockwerken:** je Stockwerk eine Fensterreihe (oben DG/OG, unten EG/Keller), Außenbereiche wie der Vorgarten als Laterne neben dem Haus. Das Stockwerk kommt aus Home Assistant (Bereiche › Stockwerke), sonst aus dem Namen („Flur OG“, „Vorgarten“).
- **Räume im Haus anordnen:** „⋯“ am Haus öffnet das Fenster – je Raum Stockwerk wählen und mit ‹ › die Reihenfolge von links nach rechts festlegen; „Automatisch anordnen“ setzt zurück.

## 0.101.0 – 2026-11-27

### Neu – Kraftwerk › Bericht (bisher „Verlauf“)
- **Energie pro Tag eines Monats:** je Tag nach oben Solar (selbst genutzt, eingespeist), nach unten Netzbezug; Stern am besten Solartag; Monate blättern (‹ ›, Kalender = dieser Monat). **Ein Tipp auf einen Balken öffnet den Tag** – je Stunde, mit Kennzahlen und Kosten.
- **Kosten und Vorteil:** Netzbezug, Einspeisung, selbst genutzter Solarstrom und Bilanz als Säulen; „Ohne Solar hättest du gezahlt“ und „Vorteil durch Solar“. Preise aus dem Energie-Dashboard (fest oder Entität, sonst aus den Kosten-Zählern).
- **Geräte aus dem Energie-Dashboard** („Einzelne Geräte“): Verbrauch im Monat, Kosten und Anteil am Hausverbrauch, dazu „Rest (ohne eigene Messung)“.
- **Sparschwein:** Vorteil durch Solar seit Beginn der Aufzeichnung (mit heutigen Preisen). Mit den **Anschaffungskosten** (Kraftwerk › Einstellungen › Anschaffung der Solaranlage): wie viel schon bezahlt ist und wann sich die Anlage etwa bezahlt gemacht hat.

### Geändert
- **Verbraucher jetzt:** Die Geräte aus dem Energie-Dashboard erscheinen automatisch mit ihrem Namen unter dem Energiefluss – mit ihrer Leistung aus dem Dashboard bzw. dem Leistungs-Sensor am selben Gerät.

## 0.100.0 – 2026-11-27

### Geändert – Heizwerk › Lüften übersichtlich (Handy und Tablet)
- **Nach Handlungsbedarf geordnet:** oben „Jetzt lüften“ (stoßlüften, Fenster schließen, lange offen, Schimmelgefahr), darunter „Lüftet gerade“, unten „Alles gut“ als kompakte, aufklappbare Liste mit Ampelpunkt, Feuchte und „zuletzt gelüftet“ (zugeklappt, solange oben etwas zu tun ist).
- **Eine Aussage je Raum** mit einer Farbe, z. B. „Jetzt 10 Min. stoßlüften“; alle Zahlen im Fenster des Raums (Antippen) unter „Alle Werte“.
- **Laufende Lüftung als Ring** mit Restzeit (läuft sekundengenau) und drei Haken: Zeit, Feuchte gesunken, Raum kühler.
- **Kleine Anzeigen statt Zahlenblöcken:** Feuchte als Balken mit Strich an der Grenze, Wasser in der Luft drinnen/draußen als zwei Balken („trocknet“ / „trocknet nicht“), Schimmel als Ampelpunkt, CO₂.
- **Woche als Mini-Leiste:** Lüften je Tag der letzten 7 Tage, Mond = nachts offen.
- **Feste Farben:** Türkis = lüften/Fenster, Orange = bald bzw. lange offen, Rot = Schimmelgefahr, Grau = alles gut.
- **Kopfkarte einfacher:** groß, was zu tun ist, die besten Lüftzeiten als Knöpfe, Richtwert und Tipps hinter ⓘ, Einstellungen am Zahnrad.
- **Lüftzeiten als Tagesleiste:** 24 Stunden mit gut (trockene Luft, kein Regen), Regen, Nacht und den besten Zeiten.
- **Tablet:** Wand-Kacheln je Raum – große Feuchte, eine Statuszeile, Farbe nach Zustand, beim Lüften Ring und Restzeit; Antippen öffnet die Details.

## 0.99.0 – 2026-11-27

### Neu – Lichtwerk im Tabletmodus
- **Haus bei Nacht:** oben eine Hausgrafik mit einem Fenster je Raum – es leuchtet in der Lichtfarbe, wenn dort Licht an ist (heller je Helligkeit). Antippen öffnet den Raum bzw. die Leuchte. Daneben groß „3 von 4 an“ und was auffällt (von Hand, niemand zu Hause, nicht erreichbar).
- **Zeitleiste des Abends:** von jetzt bis zum Sonnenaufgang bzw. der letzten Schaltung – geplante Schaltungen mit Uhrzeit und welche Lichter („23:00 · 2 Lichter“), Sonnenunter- und -aufgang, die Dunkelheit schattiert. Antippen öffnet die betroffenen Lichter.
- **Stimmungen als Knöpfe:** Gemütlich, Fernsehen, Nachtlicht und Alles aus für alle Lichter, die gerade an sind; im Raum-Fenster alle Stimmungen für den ganzen Raum. Jede Leuchte bekommt nur, was sie kann (Farbe, Weißton, Helligkeit).
- **Eingeschaltete Lichter groß:** Lampe mit Schein in der echten Lichtfarbe, Kachel leicht getönt, der Pegel von unten zeigt die Helligkeit. **Hoch/runter wischen dimmt**, Tippen schaltet aus, lange drücken öffnet Helligkeit und Farbe (auch über „…“).
- **Ablauftimer als Ring** um die Lampe (Bewegung bzw. HmIP), dazu „aus in 1:40“.
- **Ausgeschaltete Lichter klein** darunter als Knöpfe: Lampe schaltet ein, Name öffnet das Fenster; mit „an 16:30“ bzw. „von Hand aus“. Nicht erreichbare schraffiert mit Warnzeichen.
- **Spalten nach Anzahl:** 2 bzw. 3 Spalten, ab 7 Lichtern 4; ab 9 eingeschalteten nach Raum gruppiert. Im Hochformat 2 Spalten. Die Seite scrollt, statt zu blättern.
- **Nachts** (Sonne unter dem Horizont) treten ausgeschaltete Lichter zurück, eingeschaltete leuchten.

## 0.98.1 – 2026-11-27

### Behoben (Heizwerk › Lüften)
- **Lüften übersteht einen Neustart von Home Assistant:** Bisher galt ein offenes Fenster nach dem Neustart als „gerade geöffnet“ – Lüft-Timer, „genug gelüftet“, die gewollte Nacht beim Schlafzimmer und „Fenster lange offen“ begannen von vorn, und eine Lüftung über den Neustart hinweg fehlte in der Bilanz. Jetzt merkt sich Heizwerk, seit wann jedes Fenster offen ist, die laufenden Lüftungen und wie oft „Fenster schließen“ heute kam. Ist das Fenster während des Neustarts zugegangen, kommt die Lüftung mit voller Dauer in die Bilanz.

## 0.98.0 – 2026-11-27

### Geändert (Heizwerk › Lüften) – absolute Luftfeuchte
- **„Genug gelüftet“ nach Wasser in der Luft:** Beim Lüften kühlt der Raum ab – die relative Feuchte sinkt dann kaum oder steigt sogar, obwohl viel Wasser hinausgeht. Jetzt zählt die absolute Feuchte (g/m³): genug, wenn so viel Wasser hinaus ist wie 10 %-Punkte bei der Anfangstemperatur (höchstens die Hälfte des Unterschieds zu draußen). Grund z. B. „Feuchte 11,0 → 8,9 g/m³“. Ohne Außenwerte wie bisher.
- **„Feuchte steigt schnell“ (Duschen, Kochen) und Nachheizen nach dem Duschen** aus der absoluten Feuchte: kein Fehlalarm mehr, wenn der Raum abkühlt (Heizung regelt herunter, Fenster). Die Grenze bleibt „%-Punkte in 15 Min.“, umgerechnet bei der Raumtemperatur.
- **Anzeige je Raum** auf der Seite Lüften: „9,1 g/m³ – Wasser in der Luft · draußen 4,2 g/m³ – Lüften trocknet“ (bzw. „trocknet nicht“).
- Ob ein Raum zu feucht ist, sagt weiter die relative Feuchte (Grenze je Raumart) – sie entscheidet über Schimmel und Wohlgefühl.

## 0.97.0 – 2026-11-27

### Geändert
- **Bildschirmschoner nur mit Wichtigem:** Im Tabletmodus zeigt der Bildschirmschoner nur noch Warnungen (z. B. Sturm, Fenster offen bei Regen, amtliche Warnungen) – keine normalen Hinweise mehr. Diese stehen weiter unter der Glocke. Die Müllabfuhr steht dafür wieder bei den Terminen.

### Behoben (Heizwerk › Lüften)
- **Kein „morgens lüften“ nach einer Nacht bei offenem Fenster:** War das Fenster nachts mindestens 30 Min. offen (zwischen „Nachts ab“ und der Erinnerungszeit), entfällt die Erinnerung – in jedem Raum, auch wenn das Fenster vor der Erinnerung schon wieder zu ist. Bisher galt das nur für Räume, in denen das Fenster nachts offen bleiben darf.

## 0.96.0 – 2026-11-24
- Wetter: Antippen der Wetterkachel öffnet Details – jetzt (gefühlt, Wind/Böen, Feuchte, Sonne), Satz zum Tag, amtliche Warnungen, 24-Stunden-Kurve mit 0°-Linie, Regen und Nacht, 7 Tage mit Spannbalken, Regen und Wind, „Fürs Haus“ (Böen, Frost/Mäher, Regen bei offenen Fenstern, Lüften, kälteste Nacht, Sonne, Mähen).
- Handy-Kachel: Regenbalken mit Wahrscheinlichkeit je Stunde und eine „Fürs Haus“-Zeile.
- Tablet: Wetter auf der Startseite mit Satz, 5 Tagen und Hinweisen; Bildschirmschoner zeigt den Satz.
- Fix: „jetzt“ zeigt den gemessenen Wert statt der Vorhersage; „20 Uhr Uhr“ behoben.

## 0.95.0 – 2026-11-24

### Neu (Benachrichtigungen)
- **Modul-Logo in jeder Benachrichtigung:** Man sieht sofort, aus welchem Modul eine Meldung kommt – z. B. das Wachwerk-Logo bei „Niemand zu Hause – noch offen“, das Heizwerk-Logo bei „Fenster lange offen“, das Hauswerk-Logo bei Müll und Wartung.
  - **Mitteilung in Home Assistant:** das Logo vor dem Text.
  - **App auf dem iPhone:** das Logo als kleines Bild rechts in der Mitteilung (nicht, wenn schon ein Kamerabild dabei ist, z. B. bei der Klingel).
  - **App auf Android:** das Logo als großes Symbol, dazu das Modul-Symbol in der Statusleiste.
- Abschaltbar unter Benachrichtigungen › Empfänger › „Modul-Logo in Benachrichtigungen“. Die Vorschau je Anlass zeigt das Logo mit.

## 0.94.1 – 2026-11-23

### Geändert
- **Hausmodi-Knöpfe ausgeblendet:** „Gute Nacht“, „Guten Morgen“, „Wir gehen“ und „Wir sind da“ stehen nicht mehr auf der Startseite und am Tablet. Wieder einblenden unter Einstellungen › Haus › Hausmodi › „Knöpfe auf der Startseite“; die Schritte je Modus bleiben gespeichert.

## 0.94.0 – 2026-11-23

### Neu (Darstellung)
- **Design „Weihnachten“** unter Darstellung › Design: dunkles Tannengrün mit Kerzenrot und Gold, eine leuchtende Lichterkette unter der Kopfzeile (rot, gold, grün, blau, leise funkelnd) und ruhiger Schneefall im Hintergrund. Eine eigene Akzentfarbe gilt weiter. Am Tablet unter Darstellung › Tabletmodus › Hell/Dunkel ebenfalls wählbar („Weihnachten“, oder „Wie Darstellung“). Ist am Gerät „Bewegung reduzieren“ eingestellt, stehen Schnee und Lichter still.

## 0.93.1 – 2026-11-23

### Geändert (Benachrichtigungen › Frost erwartet)
- **Frostwarnung einmal am Tag zu fester Uhrzeit:** Standard jetzt täglich um 07:00 Uhr – solange Frost vorhergesagt ist, kommt die Nachricht genau einmal am Tag, auch wenn die Vorhersage zwischendurch über und unter die Grenze schwankt (das löste bisher immer neue Warnungen aus). Einstellbar unter Benachrichtigungen › Anlässe › Frost erwartet › „Senden“: sofort oder täglich um 6:00 bis 20:00 Uhr.

## 0.93.0 – 2026-11-22

### Neu – Nachrichten mit Knöpfen (Home-Assistant-App)
- Nachrichten an die Home-Assistant-App tragen jetzt passende Knöpfe – erledigen, ohne die App zu öffnen:
  - **Licht an, niemand zu Hause:** Alle aus · Gesehen
  - **Niemand zu Hause – noch offen:** Lichter aus · Gesehen
  - **Fenster lange offen**, **Fenster offen – Regen/Sturm:** In 30 Min. · Gesehen
  - **Fenster schließen (Lüften):** 10 Min. später · Gesehen
  - **Tür/Tor lange offen:** Schließen (bei Toren) · In 30 Min. · Gesehen
  - **Mäher fährt heim:** Garten frei (Melder 1 Std. nicht beachten) · 2 Std. belegt
  - **Wartung fällig:** Erledigt · In 1 Woche
  - **Müllabfuhr**, **Batterie schwach**, **Mähroboter braucht Hilfe:** Erledigt bzw. Gesehen
  - **Wochenbericht:** Hauswerk öffnen · **Es hat geklingelt:** Wachwerk öffnen
- **Gesehen** = derselbe Anlass meldet sich erst wieder, wenn er erledigt war und neu auftritt. **Später** = bis dahin Ruhe, dann erneut, falls noch aktuell.
- Jeder Knopf wirkt einmal und nur 12 Stunden; danach passiert nichts. Im Protokoll steht, wer ihn gedrückt hat („Knopf in der Nachricht · Jens“). Eine neue Nachricht zum selben Anlass ersetzt die alte auf dem Handy.
- Unter Benachrichtigungen zeigt die Vorschau je Anlass die Knöpfe mit. Andere Kanäle (Pushover, Telegram, Ansagen …) bleiben unverändert.

### Geändert – überall dasselbe Muster
- **Zahnrad oben im Fenster** führt zu den Einstellungen des Geräts: Raum (Heizwerk-Schnellmenü), Rollladen, Leuchte, Mähroboter, Bewässerung, Termine.
- **„Warum so?“ mit „Rückgängig“:** Rollladen- und Leuchten-Fenster zeigen oben den Grund, die letzte automatische Änderung („Zuletzt 16:42: 20 % offen · Beschattung“) und – bis 3 Stunden danach – **Rückgängig** (zurück auf die Stellung bzw. den Zustand davor; danach wartet die Automatik wie nach jeder Änderung von Hand). Heizwerk zeigt „Warum“ wie bisher im Schnellmenü.

## 0.92.0 – 2026-11-22

### Neu – Heizwerk › Therme
- **Eigener Reiter „Therme“** zwischen Lüften und Bericht. Heizwerk erkennt die Therme (myVaillant u. Ä.: Vorlauf-Soll, Heizkurve, Raumsoll, Fußpunkt, Heizgrenze, Außenfühler, Anlagendruck, Zustand, Warmwasser, Störung) und die eigenen Fühler: Vorlauf/Rücklauf der Fußbodenheizung am Namen, den Heizkreis-Fühler am selben Gerät (z. B. Shelly mit drei Fühlern). Alles wählbar unter Heizwerk › Einstellungen › Therme & Heizkurve.
- **Thermengrafik:** Therme mit Flamme (bewegt sich beim Heizen), Vorlauf und Rücklauf mit Temperaturen und Soll, Heizkörper, Mischer und Fußbodenheizung mit Vorlauf, Rücklauf und Spreizung, Warmwasserspeicher (Ist/Soll) und Anlagendruck als Anzeige.
- **Heizkurve:** die Kurve der Therme (Steilheit, Raumsoll, Fußpunkt, Heizgrenze) neben einer **Beispiel-Heizkurve** nach Auslegung – Heizkörper (Standard 55 °C bei −12 °C) und Fußbodenheizung (35 °C) – und den **gemessenen Stundenwerten der letzten 14 Tage** (Vorlauf-Soll, Heizkreis, FBH-Vorlauf) aus den Statistiken. Tabelle bei −10, 0 und 10 °C außen.
- **Abgleich in Worten,** je mit dem, was zu tun ist: Raumsoll der Therme höher als die Räume brauchen (hebt die ganze Kurve an), Kurve steiler oder flacher als das Beispiel – abgestimmt mit dem Bericht › Heizleistung (nicht flacher stellen, solange ein Raum knapp ist), Abweichung der Therme von der Formel, Heizkreis unter Soll, Fußbodenheizung zu heiß bzw. Spreizung, Anlagendruck, Störung.

## 0.91.0 – 2026-11-22

### Neu (Heizwerk › Bericht)
Jeder neue Bericht endet mit einer Zeile, was zu tun ist.
- **Verbrauch nach Wetter:** Gasverbrauch je Tag mit Gradtagen (wie kalt es war) und **kWh je Gradtag** im Vergleich zum Zeitraum davor – z. B. „Wetterbereinigt 7 % sparsamer“. Kosten, wenn im Energie-Dashboard ein Preis eingetragen ist. Der Zähler kommt aus dem Energie-Dashboard (Gas) bzw. dem ersten Gaszähler; m³ werden mit dem Faktor von der Gasrechnung umgerechnet (Heizwerk › Einstellungen › Gaszähler für den Bericht, Standard 10,3 kWh/m³).
- **Anteil je Raum:** wohin die Wärme geht – geschätzt aus der Ventilöffnung, mit kWh und Kosten je Raum.
- **Pünktlich warm:** je Raum, ob er zu Beginn der Komfortzeit warm genug ist bzw. wie viele Minuten später, ob er gar nicht warm wurde oder unnötig früh – mit Tipp „früher“ bzw. „kürzer vorheizen“. Zählt ab jetzt; erste Aussage nach zwei Komfort-Beginnen.
- **Was das Absenken bringt:** Stunden und geschätzte kWh für Eco laut Heizplan, niemand zu Hause, Urlaub und Fensterpause. Gezählt wird, wie viel kühler der Raum wirklich war, nicht der eingestellte Wert. Zählt ab jetzt.
- **Geräte:** was jetzt Aufmerksamkeit braucht (Batterie, nicht erreichbar) und was in den letzten Tagen auffiel (z. B. „übernimmt den Sollwert nicht“, 3×).

### Geändert
- **Raum hinter dem Gerät:** Leuchten heißen in Lichtwerk-Bericht, Kopfkachel, Tablet-Kachel, „Licht an, niemand zu Hause“ und im Check beim Gehen jetzt z. B. „Fenster · Wohnzimmer“ – außer der Raum steckt schon im Namen. Ebenso die Geräte im neuen Heizwerk-Bericht.

## 0.90.0 – 2026-11-22

### Behoben (Heizwerk › Bericht › Heizleistung)
- **„Überheizt“ war fast immer zu hoch:** Gezählt wurde auch die Eco-Zeit – nach dem Absenken ist ein Raum aber natürlich noch Stunden wärmer als sein Eco-Wert. Jetzt zählt „zu warm“ nur in der Komfortzeit. Ältere Tage, die das noch nicht unterscheiden, bleiben dafür außen vor (der Wert erscheint wieder, sobald genug neue Tage da sind).
- **Nach dem Lüften kein „zu kalt“ mehr:** Die Aufheizzeit nach dem Schließen des Fensters (Heizkörper 30 Min., Fußbodenheizung 3 Std.) zählt nicht mehr gegen „warm genug“.
- **Keine widersprüchlichen Aussagen mehr:** kein „Reserve“ (Vorlauf senken) zusammen mit „bei Frost zu kalt“ (Heizkurve anheben); kein „heizt schnell auf“ bei „zu schwach“; „braucht lange zum Aufheizen“ bei einem Raum, der trotzdem warm wird, nur als Hinweis statt Warnung; zu kalt und zu warm zugleich heißt jetzt „Mal zu kalt, mal zu warm“ (Temperatur schwankt). „Bei Frost zu kalt“ erst, wenn es dort unter 85 % liegt. Fehlen Ventilwerte, behauptet der Bericht keine Ursache mehr (vorher „Ventil im Schnitt ? %“).
- „Ventil ganz auf“ kann nicht mehr über 100 % liegen.

### Geändert – klarere Sprache
- Urteile: **Passt**, **Passt · Reserve**, **Knapp**, **Zu schwach** (statt „Reicht nicht“), **Thermostat prüfen** (statt „Messung prüfen“).
- Kennzahlen: **Warm genug** (statt „Komfort erreicht“) und **Zu warm** (statt „Überheizt“), jeweils „der Komfortzeit“; **Ventil offen Ø …** mit „… % der Heizzeit ganz auf“; „Warm genug bei Frost / mild“.
- Hinweise sagen, was es bedeutet und was hilft, z. B. „Zu kalt, aber das Ventil bleibt fast zu – das Thermostat regelt zu früh ab, vermutlich misst es am Heizkörper zu warm“. Zahlen mit deutschem Komma.

## 0.89.0 – 2026-11-22

### Neu (Termine)
- **Übersicht der Termine:** Ein Tipp auf die Kachel „Termine“ (Tablet-Startseite) bzw. „Alle“ im Widget „Termine“ öffnet die nächsten 14 Tage aus allen Kalendern – nach Tagen gruppiert (Heute, Morgen, Wochentag mit Datum), mit Uhrzeit von–bis bzw. „ganztägig“, Ort und Kalender; Müll mit Symbol je Abfallart, laufende Termine markiert.
- **Zahnrad** oben im Fenster führt zu den Kalender-Einstellungen (vorher öffnete die Kachel direkt die Einstellungen).

## 0.88.0 – 2026-11-22

### Neu (Hauswerk › Wochenbericht)
- **Wochenbericht mit KI formulieren** (optional, Einstellungen › Haus › Wochenbericht): Über die Home-Assistant-Schnittstelle „AI Task“ (z. B. OpenAI, Google, Ollama) wird aus dem Bericht ein kurzer Text mit Zusammenhängen und einem Tipp – z. B. „Das Kinderzimmer war 23× offen und hat dadurch gut 20 % mehr geheizt als in der Vorwoche. Tipp: lieber 5 Min. stoßlüften statt kippen.“
- **Die Zahlen rechnet weiter Hauswerk:** je Raum Heizstunden, Fensteröffnungen und Fensterpause mit Vorwoche, Ø Temperatur, Heizleistung und Auffälligkeiten, Außentemperatur mit Vorwoche, Licht je Leuchte mit „von Hand“ und Vorschlägen, dazu Energie, Mähen, Klingel und Wartung. Die KI bekommt nur diese Fakten und die Vorgabe, nichts zu erfinden.
- **Sicher im Alltag:** Antwortet die KI nicht (Netz, Kontingent, 90 s Zeitlimit), kommt der normale Bericht; im Protokoll steht „Wochenbericht ohne KI“. An den KI-Dienst gehen Raum- und Gerätenamen und Wochenwerte, keine Personen.
- **Vorschau: normal und mit KI** nebeneinander im Fenster; die KI-Entität ist wählbar (leer = erste gefundene).

## 0.87.0 – 2026-11-22

### Neu (Lichtwerk › Leuchte antippen)
- **Farbe und Weißton von Hand:** Kann eine Leuchte Farbe bzw. Farbtemperatur, zeigt ihr Fenster neben der Helligkeit jetzt
  - **Vorschläge** – Stimmungen mit passender Helligkeit: Gemütlich, Abendessen, Lesen, Konzentriert (Weißtöne) sowie Fernsehen, Kaminfeuer, Sonnenuntergang, Weihnachten und Party (Farbe),
  - **Weißton:** Kerze, Warmweiß, Hellweiß, Neutral, Tageslicht – im Bereich, den die Leuchte kann,
  - **Farbe:** zehn Farbtupfer (Kaminfeuer, Bernstein, Rot, Rosa, Lila, Blau, Eisblau, Türkis, Grün, Gelb) und „Eigene“ mit Farbwähler.
- Ein Tipp schaltet sofort, das Fenster bleibt offen zum Ausprobieren; die aktuelle Farbe ist markiert. Gilt als „von Hand“ (Automatik wartet wie beim Dimmen) und steht mit Farbe im Protokoll. Leuchten, die nur an/aus können, zeigen wie bisher nur die Knöpfe.

## 0.86.1 – 2026-11-22

### Behoben
- Prüfung von Home Assistant (hassfest): Der Wochenbericht liest das Energie-Dashboard – „energy“ ist jetzt als optionale Abhängigkeit eingetragen. Bitte direkt 0.86.1 installieren; alles Neue aus 0.86.0 steht unten.

## 0.86.0 – 2026-11-22

### Neu: Modul Wachwerk (Sicherheit)
- Findet **Rauch-, CO- und Wassermelder**, **amtliche Warnungen** (NINA, DWD), **Türen & Tore**, die **Alarmanlage** (z. B. Alarmo) und die **Klingel** automatisch.
- **Rauch oder CO:** wichtige Nachricht (auch in der Ruhezeit), alle Rollläden fahren hoch und alle Lichter gehen auf 100 % – als Fluchtweg (beides abschaltbar). **Wasser:** wichtige Nachricht.
- Warnungen mit Überschrift und Text, Tür bzw. Tor lange offen, **Check beim Verlassen** (Türen, Fenster, Lichter), Klingel mit Kamerabild.
- Eigene Seite, Wand-Kacheln im Tabletmodus, Kachel auf der Tablet-Startseite, Zeile im Bildschirmschoner, Hinweise unter der Glocke, Protokoll-Filter und Einstellungen im Reiter Wachwerk.

### Neu: Hausdienste (ohne eigenes Modul)
- **Hausmodi** als Knöpfe auf der Startseite: „Gute Nacht“, „Guten Morgen“, „Wir gehen“, „Wir sind da“ – Lichter, Rollläden, Heizung (Eco), Anwesenheit, Mähroboter und Alarmanlage mit einem Tipp; danach steht da, was noch offen ist. Schritte je Modus unter Einstellungen › Haus › Hausmodi.
- **Wartung:** Aufgaben mit Intervall (Vorlagen wie Rauchmelder testen, Heizkörper entlüften, Filter …) mit „Erledigt“; automatisch dabei sind schwache Batterien, Melder am Lebensende und die Mähermesser. Fälliges steht unter der Glocke.
- **Wochenbericht:** einmal pro Woche (Standard Sonntag 18:00) je Modul eine Zeile – Heizen und Lüften, Energie, Licht, Mähen, Klingel und Warnungen, fällige Wartung. Mit Vorschau und „Jetzt senden“.
- Neue Benachrichtigungs-Anlässe unter Wachwerk und Hauswerk.

## 0.85.0 – 2026-11-22

### Neu (Beetwerk › Mähplan)
- **Feiertage aus dem Arbeitstage-Kalender:** Der Mähplan kennt jetzt Feiertage und Brückentage (Werktag, aber laut Workday-Kalender kein Arbeitstag – wie in Heizwerk und Rollwerk). Neue Auswahl **„An Feiertagen“**: *wie Sonntag* (Standard – ist Sonntag kein Mähtag, wird auch am Feiertag nicht gemäht), *nicht mähen (Feiertagsruhe)* oder *wie der Wochentag*.
- Im Mähplan der Mäher-Karte ist der Tag mit „*“ markiert und zeigt „Feiertag“; was dort ausfällt, holt Beetwerk an den nächsten Mähtagen nach. Ohne gewählten Arbeitstage-Kalender verweist das Fenster auf Einstellungen › Kalender.

## 0.84.0 – 2026-11-22

### Geändert (Tabletmodus, Beetwerk)
- **Beetwerk wie die anderen Module:** Die Seite Garten zeigt im Tablet Wand-Kacheln – je Kachel Name, eine große Zahl und eine Statuszeile, darunter große Knöpfe:
  - **Mähroboter:** Bild im Zustand, Akku in %, „Mäht · seit 42 Min.“ bzw. „In der Station · wartet – es regnet“ oder „Winterpause“; Knöpfe Mähen/Pause und Zur Station.
  - **Garten:** „frei“ oder „belegt“ (Kamera bzw. „Garten belegt“), Knöpfe 2 Std. belegt / Bis heute Abend bzw. Wieder frei.
  - **Je Bewässerungs-Zone:** Bedarf in Min. bzw. Restzeit beim Gießen, Bilanz; Knopf Gießen bzw. Stopp.
- Antippen öffnet die Details im Fenster: die Karte des Mähroboters mit Zeitplan/Mähplan und Mähzeiten bzw. die Bewässerung mit allen Zonen. Wie bei den anderen Modulen gilt Darstellung › Tabletmodus › Kacheln (Automatisch: Details nach dem ersten Antippen).

## 0.83.3 – 2026-11-22

### Behoben (Heizwerk › Fensterpause)
- **Wandthermostat wurde bei offenem Fenster nicht abgesenkt:** War ein Fensterkontakt in der CCU nur mit einem Heizkörper-Thermostat verknüpft (nicht mit dem Wandthermostat), überließ Heizwerk die Fensterpause des ganzen Raums der CCU – das Wandthermostat blieb auf dem alten Sollwert. Jetzt überlässt Heizwerk der CCU nur die Thermostate, mit denen der Fensterkontakt wirklich direkt verknüpft ist (ein verknüpftes Wandthermostat nimmt seine verknüpften Heizkörper mit). Alle anderen – ohne Verknüpfung also alle – senkt Heizwerk selbst auf die Fenstertemperatur. Die Ursache am Raum nennt beides („die CCU senkt … ab, Hauswerk senkt WTH Wohnzimmer“).
- Im Protokoll heißt eine Sollwert-Änderung bei offenem Fenster ohne Verknüpfung „Sollwert bei offenem Fenster“ statt „Fensterfunktion HmIP“; „HmIP“ an der Wand-Kachel nur, wenn die CCU das Wandthermostat selbst absenkt.

## 0.83.2 – 2026-11-22

### Geändert (Bildschirmschoner)
- **Beetwerk in der Winterpause:** nur noch die Schneeflocke – ohne Akku und ohne „winterpause“.

## 0.83.1 – 2026-11-22

### Behoben (Heizwerk)
- **Fensterfunktion der CCU galt als „von Hand“:** Ist der Fensterkontakt in der CCU direkt mit dem Thermostat verknüpft, senkt die CCU beim Öffnen sofort ab (z. B. auf 12 °C) – noch bevor Heizwerks Fensterpause beginnt. Heizwerk hielt das für eine Änderung von Hand („Manuell 12,0°“), die bis zum nächsten Planwechsel gegolten hätte, und stellte in der Wartezeit sogar zurück. Jetzt gilt: Ändert sich der Sollwert, während ein Fenster offen ist oder bis 3 Min. nach dem Öffnen/Schließen, ist das die Fensterfunktion („Fensterfunktion HmIP: 12,0 °C“ im Protokoll), kein „von Hand“. Den verknüpften Thermostaten sendet Heizwerk in dieser Zeit nichts.

### Geändert (Tabletmodus)
- **Fenster offen auf jeder Raumkachel:** oben rechts das Fenster-Symbol mit der Dauer („4 Min.“), die Kachel in Türkis. Senkt die CCU über die Direktverknüpfung ab, steht „Fenster offen · HmIP 12,0°“ (der Sollwert am Thermostat), sonst „Fenster offen“ mit Heizwerks Wert.

## 0.83.0 – 2026-11-22

### Neu (Heizwerk › Lüften)
- **Schlafzimmer: Fenster darf nachts offen bleiben.** Zwischen 21:00 und 07:30 (einstellbar unter Lüften & Schimmelschutz) gilt ein offenes Fenster im Schlafzimmer als gewollt: kein „Fenster schließen“, kein „Fenster lange offen“ und kein „Kippen kostet Wärme“. Die Heizung bleibt solange in der Fensterpause.
- Ist das Fenster am Morgen noch offen, kommt einmal „Fenster schließen – Nacht vorbei“. „Morgens lüften“ entfällt nach einer Nacht bei offenem Fenster.
- Raumkachel und Seite Lüften zeigen „Nachts bei offenem Fenster – gewollt“ mit Mond-Symbol. Die Nacht zählt in der Bilanz extra („2× nachts offen“) und verfälscht weder Lüftdauer, Wärme noch die gelernte Lüftdauer.
- Automatisch für Räume mit Raumart Schlafzimmer (bzw. „Schlaf“ im Namen); je Raum unter Raum › Lüften „Nachts bei offenem Fenster schlafen“ (Automatisch / Ja / Nein) – z. B. auch fürs Kinderzimmer.

## 0.82.1 – 2026-11-21

### Behoben (Lichtwerk)
- **Licht ging nach einem Neustart von Home Assistant an:** Bei Profilen mit dem Auslöser „Rollläden schließen“ meldeten sich die Rollläden nach dem Neustart zuerst als „nicht verfügbar“ – Lichtwerk wertete das als „offen“. Ihr erstes „geschlossen“ danach galt als Schließen: Das Licht ging an, auch wenn es vorher von Hand ausgeschaltet war. Jetzt zählt nur ein Schließen aus einem bekannten Stand (offen → geschlossen).

## 0.82.0 – 2026-11-21

### Neu – Beetwerk plant die Mähzeiten nach Wetter (Mähplan)
- **Wochenziel statt fester Zeiten** (Einstellungen › Beetwerk › Mähplan): z. B. 12 Std. je Woche, Mähtage Mo–Sa, erlaubt 9–19 Uhr. Nach Wachstum passt Beetwerk das Ziel an die vorhergesagte Temperatur an (unter 5 °C 20 %, ab 15 °C voll, über 26 °C etwas weniger).
- **Mähen in den trockenen Stunden:** Aus der Stunden-Vorhersage legt Beetwerk die Mähzeiten so, dass nicht bei Regen und 2 Std. danach, nicht bei Frost oder Hitze, nicht im Dunkeln (Igelschutz) und nicht nach dem Gießen gemäht wird. Stündlich neu gerechnet.
- **Nachholen:** Was an den letzten Tagen ausgefallen ist (Regen, Kinder im Garten …), legt Beetwerk auf die nächsten guten Stunden – höchstens zwei Tagesmengen.
- **Robust:** Der Plan wird in die Zeitpläne des Mähers geschrieben (Robonect: je Wochentag zwei, Zeitplan 1–14) – nur was sich ändert. Der Mäher fährt danach auch, wenn Home Assistant gerade nicht läuft. Deine bisherigen Zeitpläne merkt sich Beetwerk und stellt sie beim Ausschalten wieder her. Mäher ohne Zeitpläne startet Beetwerk selbst und holt sie am Ende heim.
- **In der Karte des Mähroboters:** Mähplan der nächsten 7 Tage als Leisten mit Mähzeiten, Regen, Nässe, Hitze und Igelschutz; Ziel, geplant, gemäht und was nachgeholt wird.
- Pausen bleiben als Sicherheitsnetz: Danach schaltet Beetwerk den Mäher mit Mähplan in den Automatik-Modus (statt „Mähen“), damit er wieder seinen Zeitplänen folgt.

## 0.81.1 – 2026-11-21

### Geändert (Beetwerk › Garten)
- **Zeitplan und Mähzeiten gehören zum Mähroboter:** Sie stehen jetzt unten in der Karte des Mähroboters statt als eigene Kacheln – Zeitplan (Wochenleiste, an/aus, ändern) und Mähzeiten (Stunden je Tag, Ladevorgänge, Fehler). Die Seite Garten hat damit nur noch zwei Karten: Mähroboter und Bewässerung.

## 0.81.0 – 2026-11-21

### Neu – Benachrichtigungen mit Emoji
- Vor jedem Titel steht dezent ein passendes Emoji – auf einen Blick erkennbar: 🪟 Fenster lange offen / Fenster schließen, 🌧️ Fenster offen – Regen, 💨 Sturm, ❄️ Frost, 🪫 Batterie schwach, 📡 nicht erreichbar, 🌡️ Heizkörper bleibt kalt, 🌬️ Lüften empfohlen, 💡 Licht an, niemand zu Hause, 🆘 Mähroboter braucht Hilfe, 🧒 Mäher fährt heim, 🌙 nachts nicht in der Station, 🔧 Wartung, 🌱 Saison starten, 🗑️ Müllabfuhr, 🧺 Waschmaschine fertig, 👕 Trockner, 🍽️ Spülmaschine, ✅ andere Geräte fertig, 📬 gebündelte Meldungen, 👋 Testnachricht.
- Nur im Titel, der Text bleibt sachlich; Ansagen über Lautsprecher bleiben ohne. Abschaltbar unter Benachrichtigungen › Empfänger › „Emojis in Benachrichtigungen“. Die Vorschau je Anlass zeigt es mit.

## 0.80.1 – 2026-11-21

### Behoben
- **Hauswerk startete mit 0.80.0 nicht:** Ein Befehl für die Mäher-Zeitpläne war vor seiner Rechteprüfung eingetragen – Home Assistant konnte die Integration nicht laden. Bitte direkt auf 0.80.1 aktualisieren. Alles Neue aus 0.80.0 steht unten.

## 0.80.0 – 2026-11-21

### Neu – Beetwerk: mehr für den Mähroboter
- **Mäher mit Bild:** Die Karte auf der Seite Garten zeigt einen gezeichneten Mähroboter, der seinen Zustand zeigt – fährt (Räder und Messer drehen), lädt (Blitz), in der Station, Regen-, Hitze- oder Igelpause (Symbol des Grundes), Fehler (rot), Winterpause. Dazu „Mäht seit 42 Min.“, Akku als Balken und der nächste Start laut Zeitplan.
- **Garten frei – Kinder und Tiere:** Meldet ein Person- oder Haustier-Sensor im Garten (z. B. die Kamera) etwas, während der Mäher fährt, schickt Beetwerk ihn in die Station. Ist 30 Min. (einstellbar) niemand mehr zu sehen, startet er wieder. Wahlweise Nachricht „Mäher fährt heim“ mit Kamerabild in der Home-Assistant-App (Benachrichtigungen › Beetwerk, Standard: nur Protokoll). Auf der Seite Garten „2 Std. belegt“ und „Bis heute Abend“, z. B. zum Grillen.
- **Igelschutz:** Zwischen Sonnenuntergang und Sonnenaufgang (Puffer einstellbar) wird nie gemäht – mäht der Roboter im Dunkeln, schickt Beetwerk ihn in den Feierabend; am nächsten Tag mäht er nach seinem Zeitplan weiter.
- **Hitzepause** ab 30 °C draußen (weiter ab 2 °C kühler) und **Saison-Hinweise:** „Winterpause einlegen?“ nach 3 kalten Tagen im Herbst, „Saison starten?“ nach 5 milden Nächten im Frühjahr.
- **Zeitpläne:** Die Zeitpläne des Mähers (Robonect, 14 Stück) als Wochenleiste mit der Igelschutz-Zeit; je Zeitplan an/aus und ändern (Uhrzeit, Wochentage) – gespeichert am Mäher.
- **Verschleiß:** Hinweise unter der Glocke bei stumpfen Messern (Messerqualität bzw. Messer-Drehzahl deutlich unter dem Üblichen), alterndem Akku (Kapazität unter 70 % der besten), schwachem Signal des Begrenzungsdrahts, schwachem WLAN und Feuchte im Gehäuse.
- **Wächter:** Nachricht mit Kamerabild, wenn der Mäher außerhalb der Station keine Verbindung mehr hat, 20 Min. im Garten steht oder nachts ab 22 Uhr nicht in der Station ist.
- **Statistik:** Mähstunden je Tag (14 Tage), Ladevorgänge, Fehler und die häufigsten Fehler mit Uhrzeit („3× Mäher steckt fest, meist 14–16 Uhr“).
- **Widget „Mähroboter“** für die Startseite und eine Zeile im Bildschirmschoner („wartet – jemand im Garten“).
- Einstellungen › Beetwerk: neu „Garten frei & Igelschutz“ und „Hitze, Saison & Wächter“.

## 0.79.0 – 2026-11-21

### Neu – Wer treibt den Duty Cycle hoch?
- **Wer funkt am meisten** (Einstellungen › System › Funk-Auslastung): die Homematic-Geräte mit den meisten Befehlen in der letzten Stunde und den letzten 24 Stunden – mit Herkunft je Befehl: Heizwerk, Rollwerk, Lichtwerk, Beetwerk, Automation „…“ bzw. Skript „…“, von Hand (App) oder andere Integration. Gezählt wird jeder Befehl aus Home Assistant an ein Homematic-Gerät, seit dem letzten Neustart; Programme und Direktverknüpfungen in der CCU selbst sieht Home Assistant nicht.
- **Verlauf der Auslastung** der letzten 24 Stunden (alle 5 Min.) mit der Drossel-Grenze als Linie.
- In der Einstellungsliste steht das Gerät, das gerade am meisten funkt.

### Behoben – Heizwerk sendet nicht mehr im Kreis
- Übernimmt ein Thermostat einen Sollwert nicht – das Gerät antwortet nicht oder eine Verknüpfung in der CCU stellt ihn zurück –, sendete Heizwerk jede Minute erneut (und nach dem Zurückfallen sogar sofort). Das trieb den Duty Cycle der CCU bis 99 %. Jetzt wartet Heizwerk nach jedem Befehl die Bestätigung ab, sendet denselben Wert höchstens zweimal, dann erst nach 15 Min. und danach stündlich.
- Hinweis unter der Glocke und in der Funk-Auslastung: „Thermostat übernimmt den Sollwert nicht – 7,0 °C 3× gesendet, bleibt bei 12,0 °C · nächster Versuch 21:40“; im Protokoll „… übernimmt den Sollwert nicht“ bzw. „… wieder“. Sobald der Wert steht, geht es normal weiter.
- **Warnung bei widersprüchlicher Rolle:** Ein Heizkörper, der als Zusatzheizung (oder „Selbst“) gewählt ist, in der CCU aber mit dem Wandthermostat verknüpft ist, wird gemeldet – beide stellen sonst gegeneinander. Abhilfe: Rolle „Folgt Wand“ oder die Verknüpfung in der CCU lösen.

## 0.78.1 – 2026-11-21

### Neu (Beetwerk › Bewässerung)
- **Mehrere Ventile je Zone** (z. B. bei zu wenig Wasserdruck): Unter Einstellungen › Beetwerk › Bewässerung je Zone „Weiteres Ventil“. Die Ventile gehen nacheinander an, jedes für die berechnete Zeit; die Wasserbilanz wird erst zurückgesetzt, wenn das letzte fertig ist. Das Protokoll nennt Ventil 1/2, 2/2.
- **Ablauftimer:** Während gegossen wird, zeigt die Seite Garten groß „Fertig in 19:59“ (alle Ventile), je Zone „gießt Ventil 1/2 (Garten Links) noch 9:59 · Zone fertig in 19:59“, wartende Zonen „kommt gleich dran“; in der Kopfkachel „fertig um 05:40 Uhr“.

## 0.78.0 – 2026-11-21

### Neu – Beetwerk gießt mit Smart Irrigation
- **Zonen aus Smart Irrigation** stehen auf der Seite Garten: je Zone der berechnete Bedarf („braucht 12 Min. Wasser“), die Wasserbilanz in mm, das Ventil und – während gegossen wird – ein Countdown.
- **Bedienen je Zone:** „12 Min. gießen“ (berechnete Dauer, sonst 10 Min.), Multiplikator − / +, „Berechnen“ und „Bilanz 0“. Dazu „Alle mit Bedarf gießen“ und „Gießen stoppen“.
- **Gießplan (Einstellungen › Beetwerk › Bewässerung):** Beetwerk gießt täglich zur Startzeit (Standard 05:00) alle Zonen mit Bedarf nacheinander – Ventil auf für die berechnete Dauer, danach zu und Wasserbilanz zurück auf 0. Bei Regen jetzt oder in den nächsten 6 Stunden wird ausgelassen (abschaltbar). Der Mäher fährt solange in die Station und wartet danach. Alles im Protokoll (Filter Beetwerk). Übersteht Neustarts: eine laufende Zone wird beendet und das Ventil geschlossen.
- **Ventil je Zone:** Die Ventile von Smart Irrigation selbst sind nur Platzhalter – Beetwerk ordnet das echte Ventil (valve oder Schalter) über den Namen zu (z. B. Zone „Beet Links“ ↔ „Beet_Links“) oder du wählst es je Zone aus. Je Zone abwählbar aus dem Gießplan.
- **Bisherige Bewässerungs-Automationen** werden aufgelistet und lassen sich mit einem Tipp abschalten, damit nicht doppelt gegossen wird.
- Wetterquellen, Berechnung, Fläche, Durchfluss und Bodenart bleiben in Smart Irrigation (Link im Fenster).

## 0.77.0 – 2026-11-21

### Neu – Modul Beetwerk (Garten)
- **Eigenes Modul** mit grünem Logo in der Leiste (Handy, Tablet, PC), Seite **Garten** und Reiter **Beetwerk** unter Einstellungen. Ersetzt den Platzhalter „Garten – geplant“.
- **Mähroboter** (lawn_mower, z. B. Gardena/Husqvarna mit Robonect): Zustand (mäht, in der Station, pausiert, fährt zurück, Fehler), Akku, Status-Text, Messer-Tage, Betriebsstunden. Knöpfe **Mähen**, **Pause**, **Zur Station** – mit Robonect zusätzlich **Feierabend** und **Winterpause / Saison starten**. Mäher und Geräte-Entitäten werden automatisch gefunden.
- **Mähpause:** Mäht der Roboter bei **Regen**, **nassem Boden** (Bodenfeuchte ab 85 %), **Frost** (unter 3 °C) oder **während/nach dem Bewässern** (60 Min.), schickt Beetwerk ihn in die Station. Ist der Grund 60 Min. vorbei, startet er wieder (bis 19 Uhr, nur wenn Beetwerk pausiert hat). Alles einstellbar unter Einstellungen › Beetwerk › Mähpause; jede Pause steht im Protokoll (Filter Beetwerk).
- **Bewässerung:** Ventil (valve oder Schalter) auf/zu, Bodenfeuchte, „Gießen nötig“ und „gießt gerade“ (z. B. Smart Irrigation), Wasserbilanz.
- **Benachrichtigungen:** „Mähroboter braucht Hilfe“ bei Fehlern (Standard: wichtig) und „Messer wechseln“ nach 60 Tagen (Standard: nur Glocke) – unter Benachrichtigungen › Beetwerk.

## 0.76.1 – 2026-11-21

### Behoben (Kraftwerk › Verbraucher)
- **Name sofort vergeben:** Ein neu hinzugefügter Verbraucher bekommt gleich sein Namensfeld unter „Namen und Symbole“ – nicht erst nach Speichern und erneutem Öffnen.

### Neu
- **Geräte der Fertigerkennung sind automatisch Verbraucher:** Waschmaschine, Trockner & Co. aus Kraftwerk › Geräte erscheinen mit ihrem Namen und Symbol unter „Verbraucher jetzt“, in der Grundlast und in der Suche – ohne sie zusätzlich als Verbraucher einzutragen. Im Fenster Verbraucher stehen sie unter „Aus der Fertigerkennung – automatisch dabei“.

## 0.76.0 – 2026-11-21

### Neu – Lüften mit Rollwerk
- **Beim Lüften ganz öffnen:** Neue Option im Rollwerk-Profil unter Fenster & Lüften: Ist ein Fenster des Raums offen (Kontakt aus Heizwerk oder eigener „gekippt“-Kontakt), fährt der Rollladen ganz auf statt auf die Lüftungsstellung. Nach dem Schließen des Fensters fährt er zurück auf die Sollstellung (z. B. wieder zu). Ohne die Option wie bisher Lüftungsstellung.
- **Fenster offen bei Sturm oder Regen:** Nachricht „Fenster offen – Sturm“ bzw. „Fenster offen – Regen“ je Fenster (Anlass Sturm unter Benachrichtigungen) – für Fenster in Räumen mit Rollläden. Bei Sturm fahren die Rollläden wie bisher hoch, bei Regen bleibt der Rollladen auf Lüftungsstellung und fährt nicht herunter.

### Entfernt
- **Kosten je Lüftung** (aus 0.75.0) samt Einstellung Wärmepreis – die Wärmemenge (kWh) beim Dauerkippen und im Bericht bleibt.

## 0.75.0 – 2026-11-21

### Neu – Lüften in Heizwerk
- **Lüftdauer lernen statt Tabelle:** Aus jeder Lüftung misst Heizwerk je Raum, wie schnell die Feuchte zur Außenluft hin fällt (Luftwechsel). Ab drei Messungen gilt die gelernte Dauer – bis die Feuchte 10 % unter der Grenze liegt (ohne Feuchte-Anlass etwa 85 % Luftaustausch), 3–30 Min. Empfehlung und Lüft-Timer nutzen sie („gelernt“), die Raumkarte zeigt „gelernte Lüftdauer“; im Protokoll steht „Lüften gelernt“. Ohne Feuchtesensor bleiben die Richtwerte.
- **Nur lüften, wenn es hilft:** Ist es drinnen feucht, die Luft draußen aber nicht trockener (schwül, Nebel), kommt keine Empfehlung wegen Feuchte. Die Raumkarte sagt „Feucht – aber Lüften trocknet gerade nicht“ und, aus der Stunden-Vorhersage, „ab 21:00 Uhr trockener“. CO₂ und morgens lüften gelten weiter.
- **Beste Lüftzeit:** Aus der Stunden-Vorhersage des Wetterdienstes (Temperatur, Feuchte, Regen) die besten Zeiten der nächsten 24 Stunden – je eine am Vormittag und am Nachmittag/Abend: kein Regen, trockene Luft, möglichst wenig Wärmeverlust. Steht in der Kopfkachel der Seite Lüften („Am besten lüften: 9:00 (8°, 0,5 ct) · 14:00 …“). In der Sommerpause aus.
- **Kosten je Lüftung:** Wärmepreis unter Lüften & Schimmelschutz (Standard 12 ct/kWh). Laufende Lüftung „bisher ca. 0,05 kWh, 0,6 ct“, zuletzt gelüftet mit Kosten, 7 Tage in €, beim Dauerkippen „gekippt kostet ca. … je Stunde“; Bericht › Lüften · 7 Tage mit Spalte Kosten.

## 0.74.3 – 2026-11-21

### Geändert (Lichtwerk › Einstellungen)
- **Lichter-Liste:** Leuchten ohne Profil werden nicht mehr ausgegraut und tragen keine Marke. Leuchten mit Profil tragen den Profilnamen als Etikett neben dem Namen (z. B. „Abendlicht“); darunter steht der Raum.

## 0.74.2 – 2026-11-21

### Neu (Lichtwerk)
- **Vorschläge beim eigenen Symbol:** Beim Eintippen erscheinen passende Symbole zum Antippen – nach englischem Namen („lamp“, „ceiling“) oder deutschem Stichwort („Lampe“, „Kerze“, „Decke“, „Gong“, „Steckdose“, „Weihnacht“ …), aus rund 200 Symbolen für Licht, Haus und Geräte. Ein beliebiger anderer mdi-Name lässt sich weiter direkt eintragen.

### Geändert (Lichtwerk)
- **„Kein Profil“ je Leuchte:** In der Profil-Auswahl der Leuchte (und „Profil für alle“ im Raum) gibt es oben „Kein Profil“ – Lichtwerk zeigt die Leuchte dann nur an und schaltet sie nicht; HmIP-Direktverknüpfungen schalten weiter. Ersetzt den Schalter „Profil aktiv“; das bisherige Profil bleibt gemerkt. In der Liste steht „Kein Profil – nur anzeigen“ mit der Marke KEIN PROFIL.

## 0.74.0 – 2026-11-21

### Neu (Lichtwerk)
- **Eigenes Symbol je Leuchte:** Unter Einstellungen › Lichtwerk › Leuchte › **Symbol** aus 24 Symbolen wählen (Deckenleuchte, Kronleuchter, Stehlampe, Schreibtischlampe, Wandleuchte, LED-Streifen, Lichterkette, Kerze, Außenleuchte, Steckdose, Gong …) oder ein eigenes `mdi:`-Symbol eintragen. „Auto“ = Glühbirne wie bisher.
- Das Symbol erscheint überall: Einstellungsliste, Kacheln (detailliert, kompakt, Räume, Wand-Kacheln am Tablet), Helligkeitsfenster, Widget „Licht“, Homematic-Übersicht und Suche. Nicht erreichbare Leuchten zeigen weiter das Warnzeichen.

## 0.73.2 – 2026-11-21

### Geändert
- **Einstellungen:** Der Reiter „Haus“ trägt das Hauswerk-Logo, „System“ ein gut sichtbares Zahnrad.

## 0.73.1 – 2026-11-21

### Geändert
- **Einstellungen nur noch an einer Stelle:** Die Reiter „Einstellungen“ in Heizwerk, Rollwerk, Kraftwerk und Lichtwerk entfallen. Alle Einstellungen stehen unter dem Zahnrad (bzw. „Einstellungen“ in der Leiste) mit den Reitern Haus · Heizwerk · Rollwerk · Kraftwerk · Lichtwerk · System; dort ist dann das Zahnrad markiert. Alte Adressen wie `/hauswerk/rollwerk/einstellungen` funktionieren weiter.

### Behoben (Tabletmodus)
- **Einstellungen abgeschnitten:** Die Einstellungsseiten wurden auf eine Bildschirmseite gezwängt – Gruppen wurden zwischen den Spalten geteilt und unten abgeschnitten. Jetzt stehen sie vollständig in zwei Spalten (keine Gruppe geteilt) und lassen sich innen scrollen; ist rechts eine Einstellung geöffnet, in einer Spalte.

## 0.73.0 – 2026-11-21

### Neu – Einstellungen übersichtlicher
- **Ein Einstieg:** Oben in jeden Einstellungen die Reiter Haus · Heizwerk · Rollwerk · Kraftwerk · Lichtwerk · System. Zahnrad und die Reiter „Einstellungen“ der Module landen auf derselben Seite, nur im passenden Reiter. Die Zeilen „Module“ und „Zentrale Einstellungen“ entfallen.
- **Nach Häufigkeit geordnet:** oben „Oft gebraucht“ (Anwesenheit, Urlaub & Abwesenheit, Benachrichtigungen, Heizpläne, Tablet), darunter die Bereiche (Einrichten, Darstellung, Heizen, Räume …), ganz unten zugeklappt „Feinheiten“ (Frostschutz, Boost, Entkalken, Kalibrierung, Wärmeanforderung, Funk, Nach Neustart, Protokoll …).
- **Prüfen:** Was Aufmerksamkeit braucht (z. B. keine Personen gewählt, Homematic-Hinweise, Sensor nicht erreichbar), steht oben in einem eigenen Block.
- **Wert rechts:** jede Zeile mit ihrem Wert rechtsbündig – „2 Personen“, „5,0 °C“, „30 Min.“, „lernend“, „Mo 10:00“ –, die Beschreibung einzeilig darunter.
- **Doppeltes zusammengelegt:**
  - **Urlaub & Abwesenheit** ist ein Fenster: wann Urlaub ist (Zeitraum/Kalender) und darunter, was Heizwerk tut (absenken, Thermostate aus, Urlaubstemperatur, Frostschutz) – mit Verweis auf die Profile von Rollwerk und Lichtwerk. Erreichbar unter Haus und unter Heizwerk.
  - **Homematic-Verknüpfungen** von Heizwerk und Lichtwerk in einem Fenster unter System (umschaltbar).
  - **Lüften & Schimmelschutz** steht nur noch im Reiter Lüften („Einstellen“); die Suche findet es weiter.
- **Dieses Tablet:** eigene Zeile bzw. eigenes Fenster für Startseite, Kacheln, Bildschirmschoner, Nacht, Sperre und „Zurück zur Startseite“ – auf anderen Geräten „Als Tablet verwenden“. Darstellung verweist darauf.
- **Sofort gespeichert:** Schalter, Auswahllisten und Umschalter in den Einstellungs-Fenstern speichern ohne „Speichern“ – mit Meldung „Gespeichert · Rückgängig“. Zahlen- und Textfelder weiter mit „Speichern“.
- **Lange Fenster mit Sprungmarken** (z. B. Darstellung, Benachrichtigungen, Urlaub & Abwesenheit); auf breiten Bildschirmen stehen die Abschnitte zweispaltig.
- **PC und Tablet quer (ab 1100 px):** Das Fenster einer Einstellung öffnet rechts neben der Liste statt darüber – die Liste bleibt sichtbar.
- **Experte** als kleiner Schalter neben der Suche statt der großen Karte; Experten-Zeilen tragen ein kleines Symbol.
- **Suche findet auch Werte** („17 °C“, „lernend“), ein Treffer öffnet das Fenster direkt an der passenden Stelle und hebt sie kurz hervor. Ohne Suche steht oben „Zuletzt geändert“ mit den letzten drei Einstellungen dieses Bereichs.

## 0.72.6 – 2026-11-21

### Geändert (Tabletmodus, Heizwerk)
- **Soll-Temperatur in der Raumkachel:** hinter der Betriebsart steht die eingestellte Soll-Temperatur – „Komfort 21,0° · bis 21:00“, „Eco 18,0° · Komfort ab 18:00“.

## 0.72.5 – 2026-11-21

### Geändert (Tabletmodus, Heizwerk)
- **Betriebsart mit Symbol in der Raumkachel:** Die Statuszeile zeigt jetzt zuerst, ob der Raum gerade auf Komfort (Sofa) oder Eco (Blatt) steht – bzw. Vorheizen, Fenster, Von Hand, Abwesend … –, dahinter den nächsten Wechsel: „Komfort · bis 21:00“, „Eco · Komfort ab 18:00“.

## 0.72.4 – 2026-11-21

### Geändert
- **Tagesleiste in den Fenstern besser lesbar:** Uhrzeiten unter der Leiste (z. B. Rollwerk › Raum, „Höhe einstellen“) mit mehr Abstand zur Leiste und größerer Schrift (15 px); Stufe 1 rutscht in eine eigene Zeile, damit sich nichts überlappt. Profilnamen über der Leiste ebenfalls größer.

## 0.72.3 – 2026-11-21

### Geändert (Heizwerk, kompakte Raumkacheln)
- **Feste Plätze in jeder Kachel:** Der Name hat immer Platz für zwei Zeilen, die Zeile für Symbole (Ventil, Lüften, Fenster, Feuer) ist auch ohne Symbole reserviert. Temperatur, Soll, Betriebsart und Tagesleiste stehen dadurch in allen Kacheln einer Reihe auf derselben Höhe – auch ohne Heizplan bleibt der Platz der Leiste frei.

## 0.72.2 – 2026-11-21

### Geändert (Rollwerk)
- **Größere Knöpfe im Fenster „Höhe einstellen“:** ↑ ■ ↓ nebeneinander als große Tasten (64 px hoch, Symbol 32 px), die Behanghöhen (Offen, Halb offen …) als deutlich sichtbare Knöpfe mit 60 px Höhe und größerer Schrift.
- Im Raum-Fenster (mehrere Rollläden) haben ↑ ■ ↓ je Rollladen 56 px große Tasten.

## 0.72.1 – 2026-11-21

### Neu – Tagesleiste in den Fenstern hinter den Kacheln
- **Heizwerk:** Das Fenster eines Raums („Manuell ändern“) zeigt den Tagesplan mit Vorheizen und „Komfort bis …“.
- **Rollwerk:** „Höhe einstellen“ zeigt die Tagesleiste des Profils mit Öffnet/Schließt-Zeiten; das Raum-Fenster eine Leiste je Profil der Rollläden (mit Profilname, wenn mehrere).
- **Lichtwerk:** Das Fenster einer Leuchte und das Raum-Fenster zeigen die Tagesleiste des Profils (mit Szenen), im Raum eine je Profil.
- Nur bei eingeschalteter Automatik bzw. aktivem Profil.

## 0.72.0 – 2026-11-21

### Geändert – Tabletmodus: Wand-Kacheln nach festem Muster
- **Wieder Standard im Tablet:** Heizwerk, Rollwerk und Lichtwerk zeigen große Wand-Kacheln. Die Detailkacheln gibt es unter Darstellung › Tabletmodus › Kacheln („Details“ oder „Automatisch“).
- **Jede Kachel:** Name, eine große Zahl (48 px) und genau eine Statuszeile (16 px). Zeitleisten, Ursachen und Ventilwerte erst beim Antippen im Fenster.
  - **Heizwerk:** „21,4°“ und „Komfort bis 21:00“ (bei Abweichung z. B. „Fenster offen“, „Von Hand“).
  - **Rollwerk:** Fenster-Grafik, „50 %“ groß, darunter nur ↑ und ↓ als große Knöpfe. Fährt der Rollladen, wird der Knopf seiner Richtung zu Stopp. Räume mit mehreren Rollläden: Mittel in % und „2 von 3 offen“.
  - **Lichtwerk:** Raumkachel mit „2 von 3 an“ und großem Schalter (64 px) für alle Lichter des Raums; Statuszeile Ablauftimer, sonst welche Lichter an sind.

## 0.71.1 – 2026-11-21

### Geändert
- **Tablet: wieder die gewohnten Modul-Kacheln.** Heizwerk, Rollwerk, Kraftwerk und Lichtwerk zeigen im Tabletmodus standardmäßig wieder die Kacheln mit allen Details. Die großen Wand-Kacheln gibt es weiter unter Darstellung › Tabletmodus › Kacheln (*Automatisch* oder *Immer groß*).

## 0.71.0 – 2026-11-21

### Neu – Tabletmodus, zweiter Teil
- **Wand-Startseite:** links große Uhr, Datum, Wetter und „Jetzt wichtig“ (bzw. „Alles in Ordnung“), rechts je eine große Kachel für Heizwerk (Ø-Temperatur, heizen, offen), Rollwerk (offen/zu, nächste Fahrt), Kraftwerk (Solar, Bezug/Einspeisung), Lichtwerk (wie viele an), Termine (Müll zuerst) und Anwesenheit. Eine Seite, kein Scrollen; Tipp öffnet das Modul. Die Widget-Startseite gibt es weiter („Widgets anzeigen“ bzw. Darstellung › Tabletmodus › Startseite).
- **Zwei Stufen – Wand und Details:** Unter Darstellung › Tabletmodus › Kacheln: *Automatisch* zeigt große Wand-Kacheln, bis jemand das Tablet berührt – dann die Kacheln mit allen Details bis zum Bildschirmschoner. Oder fest *Immer groß* bzw. *Immer Details*.
- **Rollläden und Lichter je Raum:** In der Wand-Ansicht eine Kachel je Raum – „2 / 3 offen“ mit ↑ ■ ↓ für alle Rollläden des Raums bzw. „2 / 3 an“ mit einer Lampe für alle Lichter. Antippen öffnet die einzelnen Rollläden bzw. Lichter. Räume mit nur einem Gerät zeigen dieses direkt.
- **Kraftwerk in zwei Spalten:** links der Energiefluss (und „Verbraucher jetzt“, nur wenn einer über 50 W zieht), rechts „Heute“ und die Solar-Prognose.
- **Größere Tippflächen:** Unterseiten-Umschalter 48 px hoch, beim Blättern Pfeile ‹ › neben den Seitenpunkten und „Seite 1 von 2“.
- **Zurück zur Startseite** nach 2 Minuten ohne Berührung (einstellbar: nie, 1, 2, 5 Min.), offene Fenster schließen sich – der Bildschirmschoner kommt erst danach.

## 0.70.0 – 2026-11-21

### Neu – Tabletmodus neu aufgeteilt
- **Modul-Leiste links:** Start, Heizwerk, Rollwerk, Kraftwerk, Lichtwerk und unten Einstellungen als große Tasten (mindestens 64 px) am linken Rand, mit Zahl bei heizenden Räumen bzw. offenen Fenstern. Die Reiter oben entfallen.
- **Unterseiten oben** als Umschalter (z. B. Räume · Lüften · Bericht · Einstellungen) statt der Leiste am unteren Rand – mehr Höhe für die Kacheln.
- **Festes Seitenraster:** Räume, Rollläden und Lichter stehen in 2–4 Spalten × 1–3 Reihen, passend zur Bildschirmgröße. Keine Kachel wird angeschnitten; die Kacheln werden gleichmäßig auf die Seiten verteilt (5 → 3 + 2 statt 4 + 1). Seiten blättern seitwärts, unten steht „Seite 1 von 2“.
- **Wand-Kacheln, lesbar aus Abstand:** je Kachel Name (19 px), eine große Zahl (48 px) und genau eine Statuszeile (16 px); die ganze Kachel ist in der Farbe des Zustands leicht eingefärbt. Einzelheiten (Zeitplan, Ursache, Ventil …) beim Antippen.
  - **Heizwerk:** Raumtemperatur, „Soll 21,0 °C · Komfort bis 22:00“, Symbole für heizt, Fenster/Lüften, Kamin.
  - **Rollwerk:** Fenster-Grafik, „55 %“ bzw. offen/zu, Grund (Beschattung, von Hand, Tür offen …) oder die nächste Fahrt; ↑ ■ ↓ als große Knöpfe.
  - **Lichtwerk:** große Lampe zum Schalten (mit Melder-Symbol), „an“/„80 %“/„aus“, HmIP, von Hand oder Ursache und Ablauftimer.
- Detailliert/Kompakt gibt es im Tablet nicht mehr – Handy und PC bleiben unverändert.

## 0.69.0 – 2026-11-21

### Neu – Startseite und Tablet
- **„Jetzt wichtig“** oben auf der Startseite statt des Hinweis-Streifens: höchstens drei Punkte zum Erledigen, je mit Sprung an die richtige Stelle und „Erledigt“ (für heute ausgeblendet – unter der Glocke steht es weiter). Bei fertigen Geräten heißt der Knopf „Gesehen“ und quittiert direkt in Kraftwerk. „alle x“ öffnet die Glocke.
- **Bildschirmschoner:**
  - Hinweis **lange drücken** (0,7 s) blendet ihn für heute aus, ohne den Schoner zu beenden.
  - **„und x weitere Hinweise“** ist ein Knopf und öffnet direkt die Glocke.
  - **Müll nicht doppelt:** Steht die Abholung schon als Hinweis da („Heute Müllabfuhr · Biotonne“), fehlt derselbe Termin in der Terminliste.

### Neu – Lüften
- **Lüft-Bilanz je Raum als Ampel** (Heizwerk › Lüften): „gut gelüftet“, „bald lüften“ (2 Tage nicht gelüftet oder morgens über der Grenze) oder „zu selten gelüftet“ (3 Tage nicht gelüftet und morgens feucht, bzw. Schimmel-Ampel rot). Dazu die Feuchte morgens (5–9 Uhr, Mittel 3 Tage). Hinweis unter der Glocke wie „Schlafzimmer: 3 Tage nicht gelüftet, Feuchte morgens 68 %“. Nur für Räume mit Fensterkontakt.

### Behoben – Heizwerk
- **„Heizkörper bleibt kalt“ ohne Fehlalarm nach dem Lüften:** bis 30 Min. nach dem Schließen des Fensters wird nicht gemessen (die ausgekühlten Wände ziehen erst Wärme). Räume mit Fußbodenheizung oder Zusatz-Heizkörpern melden erst nach 3 Std. statt 1 Std.

### Neu – Kraftwerk
- **Solar-Prognose** (aus der Prognose im Energie-Dashboard, z. B. Forecast.Solar): Stundenbalken unter Energiefluss mit Grundlast-Linie; in der Kopfkachel „Heute ab 11 Uhr ca. 1,8 kW Überschuss – Waschmaschine & Co. dann starten“ bzw. „Heute noch ca. 1,1 kWh Solar, Spitze gegen 13 Uhr – kaum Überschuss“ (abends für morgen).
- **Grundlast** (Kraftwerk › Verlauf): niedrigster Verbrauch nachts (Median aus 7 Nächten), kWh und Kosten im Jahr mit dem Preis aus dem Energie-Dashboard; welche gemessenen Verbraucher dazu beitragen und wie viel ohne eigene Messung bleibt.
- **Akku-Rest:** gespeicherte Energie (Sensor am Gerät, z. B. „Akkuenergie“ der Solarbank – automatisch gefunden – oder Kapazität × Ladestand) und „reicht bei 300 W bis ca. 04:30“; rot mit „leer vor Sonnenaufgang“, wenn er vorher leer ist. Reserve (Standard 10 %) und Kapazität unter Einstellungen › Batterie.

## 0.68.5 – 2026-11-21

### Geändert (Lüften)
- **„Fenster schließen“ höchstens zweimal am Tag senden – je Raum.** Danach kommt die Meldung nur noch als Hinweis unter der Hauswerk-Glocke (und im Bildschirmschoner); im Protokoll steht „nur Glocke – heute schon 2× gesendet“. Ab Mitternacht zählt es neu.

## 0.68.4 – 2026-11-21

### Behoben (Benachrichtigungen)
- **„Waschmaschine fertig“ / „Trockner fertig“ abwählbar:** In der Empfänger-Karte waren die Fertigmeldungen der Geräte nur Anzeige. Jetzt lassen sie sich wie die anderen Anlässe je Empfänger an- und abwählen; gespeichert wird mit „Speichern“ direkt am Gerät (Kraftwerk › Geräte zeigt dieselbe Auswahl).

## 0.68.3 – 2026-11-21

### Geändert (Bildschirmschoner)
- **Heizwerk wieder wie vorher:** heizende Räume, offene Fenster und „niemand zu Hause“ (statt „ok“). Rollwerk, Kraftwerk und Lichtwerk bleiben schlank wie in 0.68.2.

## 0.68.2 – 2026-11-21

### Geändert (Bildschirmschoner)
- **Module schlanker:** je Modul nur noch das Wichtigste –
  - **Heizwerk:** „ok“ mit grünem Haken; nur wenn die Kopfkachel etwas zu beheben hat, „prüfen“ in deren Farbe.
  - **Rollwerk:** wie viele offen und wie viele zu (ohne Beschattung und nächste Fahrt).
  - **Kraftwerk:** Solar und Netz, ohne Akku.
  - **Lichtwerk:** wie viele Lichter an (ohne nächste Schaltung).

## 0.68.1 – 2026-11-20

### Behoben (Lichtwerk)
- **Ansicht „Räume“ ohne Melder-Symbol:** Die Leuchten-Zeilen zeigen jetzt wie die Kacheln das kleine Melder-Symbol an der Lampe. Schaltet ein HmIP-Bewegungsmelder, steht „HmIP“ mit Melder-Symbol statt des Verknüpfungs-Symbols; Bewegung aus dem Profil zeigt ebenfalls das Melder-Symbol.

## 0.68.0 – 2026-11-20

### Neu (Lichtwerk)
- **Bericht** – neuer Reiter Lichtwerk › Bericht:
  - **Letzte 7 Tage je Leuchte:** Brenndauer mit Tagesbalken, heute, Energie in kWh und wie oft von Hand geschaltet; oben die Summen.
  - **Energie:** aus einer Leistungsmessung am Gerät (automatisch erkannt) oder einer eingetragenen Leistung (Leuchte › Einstellungen › Leistung in W). Ohne beides nur die Brenndauer.
  - **Vorschläge aus dem Alltag:** Wird ein Profil an mindestens drei Tagen in 14 Tagen deutlich vor dem Plan von Hand ein- bzw. ausgeschaltet, schlägt Lichtwerk vor, es entsprechend früher zu tun („Profil „Abendlicht“: 4× von Hand eingeschaltet, im Mittel 20 Min. vor dem Plan – 20 Min. früher einschalten?“) – mit „Profil öffnen“. Brennt eine Leuchte ohne Bewegungsmelder im Mittel 5 Std. und mehr am Tag, kommt der Hinweis auf Bewegungsmelder oder früheres Ausschalten. HmIP-Schaltungen zählen nicht als von Hand.
- **Gerätezustand:**
  - **Schaltet nicht:** 30 s nach jedem Befehl prüft Lichtwerk, ob die Leuchte geschaltet hat. Wenn nicht: Hinweis an der Kachel, unter der Glocke und im Protokoll („Funk, Strom oder Schalter prüfen“); verschwindet, sobald sie wieder schaltet.
  - **Batterie schwach** (z. B. Smartkerze, ab 20 % oder Meldung „Batterie schwach“) und **Funk schwach** (unter −85 dBm) an der Kachel und im Bericht; Batterie auch unter der Glocke.

## 0.67.0 – 2026-11-20

### Neu (Lichtwerk)
- **Ausschaltzeit lernen:** Lichtwerk misst bei HmIP-Direktverknüpfungen, wie lange nach dem letzten Melden die CCU die Leuchte wirklich ausschaltet (je Leuchte und Melder, die letzten 10 Mal). Ab drei Messungen nutzt der Ablauftimer den Median statt der Einschaltdauer aus der CCU – bis dahin steht „aus in ~0:42“, danach ohne „~“. Übersteht Neustarts.
- **Szenen je Tageszeit** (Profil › Tageszeiten): ab einer Uhrzeit eigene Helligkeit und Farbtemperatur, z. B. 06:00 Morgen 60 % kühl, 09:00 Tag 100 %, 18:00 Abend 50 % warm, 22:00 Nacht 15 % – als Vorlage mit einem Tipp. Die Szene gilt bis zur nächsten, auch über Mitternacht; brennt das Licht beim Wechsel, wird übergeblendet. Nachtlicht hat Vorrang, „Licht“ und „Dynamisch“ treten zurück. Die Tagesleiste der Kachel zeigt die Szenen in ihrer Lichtfarbe und Helligkeit.
- **Ansicht „Räume“** (neben Detailliert und Kompakt): je Raum eine Kachel – Lampe schaltet alle Leuchten des Raums an bzw. aus, Melder-Symbol, „x von y an“, Profil und der nächste Ablauf. Darunter jede Leuchte als Zeile mit Zustand, HmIP bzw. von Hand, Countdown und Ein/Aus. Über das Zahnrad bekommt der ganze Raum ein Profil (und „Profil aktiv“) auf einmal – z. B. Windfang Wand und Decke gemeinsam.

## 0.66.0 – 2026-11-20

### Neu (Lichtwerk)
- **Ablauftimer bis die Leuchte wieder ausgeht** – für Licht über Bewegungsmelder:
  - **HmIP-Direktverknüpfung:** Lichtwerk liest die Einschaltdauer der Verknüpfung aus der CCU (nur lesen, z. B. 1 Min.). Solange der Melder Bewegung bzw. Anwesenheit meldet, steht „aus 1 Min. nach der letzten Bewegung“; ist er ruhig, läuft „aus in 0:42“ sekundengenau herunter.
  - **Bewegung im Profil:** genauso mit der Nachlaufzeit des Profils („Aus nach x Min. ohne Bewegung“).
  - In der kompakten Ansicht steht der Countdown neben dem Namen.

### Geändert
- **Kein Melder-Name mehr in der Kachel:** Die Markierung heißt nur noch „HmIP“, die Zeile mit dem Bewegungsmelder entfällt (das Symbol an der Lampe bleibt; der Name steht beim Antippen bzw. Darüberfahren). Auch die Kopfkachel sagt nur „… HmIP an“.

## 0.65.5 – 2026-11-20

### Geändert
- **Symbol-Erklärung zieht um:** Das „?“ oben in der Kopfzeile entfällt (mehr Platz, besonders am Handy). Die Erklärung aller Symbole und Farben steht jetzt unter **Hauswerk › Einstellungen › Darstellung › Symbole & Farben** – auch über die Suche („Symbole“, „Legende“) zu finden. Am Computer öffnet die Taste `?` sie weiterhin, mit dem aktuellen Modul zuerst.

## 0.65.4 – 2026-11-20


### Geändert (Lichtwerk)
- **HmIP auch bei abgeschaltetem Profil:** Eine Direktverknüpfung in der CCU schaltet unabhängig von Lichtwerk. Deshalb zeigen auch Leuchten ohne aktives Profil das Melder-Symbol ihrer HmIP-Bewegungsmelder und „HmIP · …“, wenn die CCU sie geschaltet hat (Kachel, kompakte Ansicht, Kopfkachel, Helligkeitsfenster). Melder aus dem Profil, „von Hand“ und Ursachen bleiben bei Profil aus weiter weg.

## 0.65.3 – 2026-11-20

### Neu (Lichtwerk)
- **Bewegungsmelder-Symbol:** Leuchten, die über einen Bewegungsmelder schalten – im Profil eingetragen oder per HmIP-Direktverknüpfung in der CCU –, tragen ein kleines Melder-Symbol an der Lampe. In der Info-Zeile steht der Melder (bei mehreren „2 Melder“, Namen beim Antippen bzw. Darüberfahren), in der kompakten Ansicht ein Melder-Symbol neben dem Namen.
- Hat ein HmIP-Bewegungsmelder die Leuchte eingeschaltet, zeigt die Markierung „HmIP · …“ das Melder-Symbol statt des Verknüpfungs-Symbols.
- Bei abgeschaltetem Profil erscheint kein Symbol.

## 0.65.2 – 2026-11-20


### Geändert (Lichtwerk)
- **„HmIP“ statt „von Hand“:** Schaltet eine Homematic-Direktverknüpfung (Bewegungsmelder, Taster) eine Leuchte, steht an Kachel, Kopfkachel, Helligkeitsfenster und im Protokoll „HmIP · S_Bewegung:Windfang“ bzw. „Windfang Wand: HmIP an/aus“ – nicht mehr „von Hand“. „Automatik übernimmt“ entfällt dann.
- Auch das **Ausschalten nach der Nachlaufzeit** der CCU wird erkannt (Melder seit höchstens 30 Min. ruhig) – selbst wenn Lichtwerk das Einschalten nicht mitbekommen hat.
- Bei abgeschaltetem Profil zeigt die Kachel auch „von Hand“ bzw. „HmIP“ nicht mehr an.

## 0.65.1 – 2026-11-20


### Geändert (Lichtwerk)
- **Profil aus = keine Angaben an der Kachel:** Ist das Profil an einer Leuchte abgeschaltet, zeigt die Kachel nur noch Name, Zustand und Helligkeit – kein „Profil … aus“, kein „Profil einschalten“, keine Ursache. Auch das Helligkeitsfenster zeigt dann weder Ursache noch Profil-Schalter.
- **Ein- und ausschalten nur noch in den Einstellungen** der Leuchte (Lichtwerk › Einstellungen › Leuchte › „Profil aktiv“); dort steht weiter „PROFIL AUS“.

## 0.65.0 – 2026-11-20

### Neu – Lichtwerk liest die Direktverknüpfungen der Homematic-CCU
- Wie in Heizwerk (nur lesen, alle 6 Stunden und auf Wunsch): Lichtwerk weiß, welche Leuchten in der CCU direkt von einem Bewegungsmelder oder Taster geschaltet werden. Eigene Taster der Leuchte (z. B. Unterputz-Aktor) werden ausgeblendet.
- **Kein „von Hand“ mehr durch die CCU:** Schaltet ein verknüpfter Melder die Leuchte ein, zeigt die Kachel „über CCU-Verknüpfung · Melder“; Lichtwerk schaltet sie nicht wieder aus, sondern wartet, bis die CCU nach ihrer Nachlaufzeit ausschaltet – dann übernimmt das Profil. Meldet die Leuchte vor dem Melder, prüft Lichtwerk nach 3 s nach und korrigiert.
- **Hinweise** unter der Glocke und im Protokoll: Leuchte wird zusätzlich zum Profil direkt in der CCU geschaltet; steht derselbe Bewegungsmelder auch im Profil, schaltet Lichtwerk doppelt (Warnung).
- **Leuchte › Einstellungen:** Abschnitt „Direktverknüpfungen in der CCU“. **Übersicht** unter Lichtwerk › Einstellungen › Homematic-Verknüpfungen mit „Neu lesen“.
- Ältere BidCos-Geräte (z. B. HM-LC-Sw1PBU-FM) antworten der CCU nur je Kanal – Hauswerk fragt sie jetzt kanalweise ab (gilt auch für Heizwerk).

## 0.64.0 – 2026-11-20

### Neu – Heizwerk liest die Direktverknüpfungen der Homematic-CCU
- Über die Integration „Homematic(IP) Local“ (Aktion „Get link peers“, **nur lesen**, alle 6 Stunden und auf Wunsch) kennt Heizwerk jetzt, welche Geräte in der CCU direkt verknüpft sind: Wandthermostat → Heizkörper, Fensterkontakt, Kanal des Fußbodenheizungs-Aktors.
- **Raum › Geräte:** Abschnitt „Direktverknüpfungen in der CCU“ mit allen Gegenstellen (Aktor mit Kanal) und welche Heizkörper nicht verknüpft sind.
- **Kopplung aus der CCU statt geraten:** Nur Heizkörper, die wirklich mit dem Wandthermostat verknüpft sind, folgen ihm – Hauswerk stellt dann nur das Wandthermostat. Nicht verknüpfte stellt Hauswerk selbst.
- **Fensterpause der CCU überlassen:** Ist jeder offene Fensterkontakt direkt mit dem Thermostat verknüpft, senkt die CCU selbst ab; Hauswerk zeigt die Pause nur an („Fenster offen – die CCU senkt über die Direktverknüpfung ab“) und sendet nichts – spart Funk. Je Raum abschaltbar.
- **Hinweise unter der Glocke** und im Protokoll: Wandthermostat ohne Verknüpfung, Heizkörper nicht mit dem Wandthermostat verknüpft (außer Zusatzheizung im Mischbetrieb), Kanäle eines Fußbodenheizungs-Aktors, die kein Wandthermostat nutzt.
- **Übersicht** unter Heizwerk › Einstellungen › Homematic-Verknüpfungen: je Raum Wandthermostat → Gegenstellen, Hinweise und „Neu lesen“.

## 0.63.2 – 2026-11-20

### Geändert (Benachrichtigungen)
- **Empfänger aktivieren und deaktivieren:** Jede Empfänger-Karte hat oben einen Schalter. Pausiert bekommt der Empfänger nichts mehr – für alle Anlässe, auch die Fertigmeldung der Geräte –, Anlässe, Zeiten und Bündeln bleiben erhalten. Oben steht „x aktiv · y pausiert“; in Anlässen und Tabelle sind pausierte Empfänger gekennzeichnet; sind alle Empfänger eines Anlasses pausiert, steht im Protokoll „alle Empfänger pausiert“. Die Testnachricht geht auch an pausierte Empfänger.
- **„Kanal hinzufügen“** steht jetzt oben im Reiter Empfänger und springt direkt zur Auswahl (die sich dabei öffnet) – kein Scrollen mehr. Die Auswahl-Chips stehen linksbündig.

## 0.63.1 – 2026-11-20


### Geändert (Lichtwerk)
- **Profil an einer Leuchte abschalten** – direkt im Helligkeitsfenster (Tipp auf den Namen), im Einstellungsfenster der Leuchte („Profil aktiv“) und wieder einschalten mit „Profil einschalten“ an der Kachel. Die Leuchte bleibt in Lichtwerk und lässt sich schalten, Lichtwerk schaltet sie nur nicht mehr; Profil und Einstellungen bleiben erhalten, andere Leuchten mit demselben Profil laufen weiter.
- Kachel zeigt „Profil „…“ aus“ statt „Automatik aus“, die Einstellungsliste „PROFIL AUS“; jede Änderung steht im Protokoll.

## 0.63.0 – 2026-11-20

### Neu – Modul Lichtwerk
- **Licht nach dem Vorbild des Blueprints „🔆 Smart Light“ (Blackshome)** – ohne Blueprint und YAML, aufgebaut wie Rollwerk: Reiter **Licht** und **Einstellungen**, eigenes Logo (Indigo), Kopfkachel, Kacheln nach Raum (detailliert/kompakt), Tabletmodus.
- **Profile = Smart-Light-Automationen** mit den Abschnitten Einschalten (Sonne sinkt, Helligkeit fällt, Uhrzeit, Entität an, Rollläden schließen), Ausschalten (spätestens um, Sonne steigt, Helligkeit steigt, Entität aus), **Bewegung** (optional, nur wenn dunkel, aus nach x Min.), Tage (auch Arbeitstage-Kalender), Licht (Helligkeit, Übergang, Farbtemperatur/Farbe), **Dynamisch** (nach Sonne oder Helligkeit), **Nachtlicht** und Ausnahmen (von Hand, Pause-Schalter, niemand zu Hause, Urlaubs-Simulation).
- **Wechsel statt Zustand** wie im Blueprint (an bei Sonnenuntergang, aus um 23:00 – um 5 Uhr nicht wieder an). Sonne und Uhrzeit werden vorausberechnet: Tagesleiste je Licht, „als Nächstes … um …“, richtiger Stand nach einem Neustart.
- **Von Hand hat Vorrang:** wer schaltet (Schalter, App, andere Automation), wird erkannt; die Automatik wartet bis zum nächsten Wechsel (oder eine Zeit) – „Automatik übernimmt“ an der Kachel.
- **Eine Vorrang-Logik mit Ursache an jeder Kachel:** Automatik aus › Pause-Schalter › von Hand › niemand zu Hause › Bewegung › Profil, z. B. „Sonne unter 2° · Nachtlicht“.
- **Assistent „Licht hinzufügen“** mit Vorlagen: Abendlicht, Außenlicht, Flur mit Bewegung, Fernsehlicht, Deko/Weihnachten, Morgenlicht.
- **Helligkeit-Fenster** mit Regler und Stufen (Aus, Nachtlicht, Normal, Hell), Lampensymbol in der echten Lichtfarbe.
- **Hauswerk-Anbindung:** Anwesenheit (niemand da → aus), Urlaub mit Anwesenheits-Simulation (Zeiten zufällig ±30 Min.), Sonnenstand, Arbeitstage; Benachrichtigungen „Licht an, niemand zu Hause“ und „Leuchte nicht erreichbar“; Widget „Licht“, Zeile in „Lage“ und im Bildschirmschoner, Suche, Legende, Protokoll mit Filter „Lichtwerk“, Diagnose, umbenannte Entitäten.
- **Bestehende Licht-Automationen** (z. B. Nachtlicht) werden unter Lichtwerk › Einstellungen aufgelistet und lassen sich nach der Übernahme mit einem Tipp abschalten.

## 0.62.0 – 2026-11-20

### Geändert – Heizpläne: klares Modell
- **Eco ist der Standard.** Wo kein Zeitfenster steht, gilt der Eco-Wert – Lücken muss niemand mit Eco füllen.
- **Komfort-Zeitfenster:** Sollwert = Komfortwert des Raums oder – optional – eine **eigene Temperatur nur für dieses Zeitfenster** (Komfort- und Eco-Wert bleiben unverändert). Beispiel: 06:00–08:00 Komfort, 17:00–21:00 Komfort mit 22 °C, sonst automatisch Eco.
- **Eco-Zeitfenster** (neu, optional): ausdrücklich Eco, z. B. mittags in einem langen Komfort-Tag.
- Ein Komfort-Zeitfenster legt nur den Sollwert fest – geheizt wird nur, wenn es kälter ist.
- **Eindeutige Zeiten:** Ende gehört nicht mehr dazu (06:00–08:00 heißt bis 07:59). Endet ein Zeitfenster vor seinem Beginn (22:00–06:00), läuft es bis zum Folgetag – auch von Sonntag auf Montag. „24:00“ = Mitternacht. Beginn = Ende ist nicht erlaubt (außer 00:00–24:00).
- **Keine Überschneidungen mehr:** Der Editor zeigt sie sofort am Zeitfenster („Zeitfenster 2 und 4 überschneiden sich am Mo 20:00–21:00“) und sperrt Speichern. Mit **„Zeitfenster X hat Vorrang“** wird das andere dort gekürzt bzw. geteilt. Auch Home Assistant lehnt überschneidende Pläne ab. „Zeitfenster hinzufügen“ schlägt eine freie Zeit vor.
- **Bestehende Pläne werden überführt:** Überschneidende Zeitfenster werden beim Start so aufgeteilt, dass wie bisher der höhere Wert gilt – jetzt eindeutig. Steht im Protokoll („Heizpläne bereinigt“). Pläne ohne Überschneidung bleiben unverändert.

### Neu – ein Sollwert, eine Ursache
- **Zentrale Vorrang-Logik:** Automatik aus › Fenster offen › Entkalken/Sommerpause › Boost/von Hand › Eco erzwungen/Party/Urlaub/abwesend/Präsenzmelder › Heizplan (mit Vorheizen); danach „höchstens x °C absenken“ und „warm genug“.
- **Ursache überall gleich:** Kachel („Heizplan: Komfort 17:00–21:00 (eigene 22,0 °C)“, „Niemand zu Hause – höchstens 17,0 °C (Plan: 22,0 °C)“, „Von Hand bis 19:30“), Schnellmenü („Warum 22 °C?“ mit Planwert) und Zeitleiste. Der Tagesbalken der Kachel kommt direkt aus der Steuerung; der Plan-Editor rechnet nach denselben Regeln (per Test abgeglichen).

## 0.61.0 – 2026-11-20

### Neu – Benachrichtigungen neu aufgebaut
- **Drei Reiter:** *Anlässe* (was löst aus) · *Empfänger* (wer bekommt was) · *Ruhezeit & Verlauf*.
- **Anlässe nach Modul** mit Modulfarbe: Heizwerk, Lüften, Rollwerk, Kraftwerk, Hauswerk. Je Anlass **eine Zeile** – „Fenster lange offen · ab 30 Min. → Pixel 8“ – mit Schalter an/aus und rotem Glöckchen bei „Wichtig“. Antippen klappt Art, Grenze, eigene Kanäle und eine **Vorschau** der Mitteilung auf.
- **„So senden“ und „Probehören“:** schickt die Beispielmeldung an die Kanäle des Anlasses bzw. spielt sie als Ansage ab.
- **Tabelle Anlass × Kanal** auf breiten Bildschirmen (PC, Tablet quer): Haken setzen, Art je Zeile wählen. Am Handy die Liste.
- **Vorlagen:** „Nur Wichtiges aufs Handy“, „Ansagen tagsüber“ (Fenster, Lüften, Müll als Ansage am Tablet 8–21 Uhr), „Ruhig“ (nur Frost und Sturm).
- **Neue Anlässe aus Rollwerk:** Sturm (Rollläden fahren hoch) und Rollladen nicht erreichbar. Kraftwerk zeigt die Fertigmeldung je Gerät mit Sprung zu den Geräten.
- **Empfänger als Karten:** je Kanal Zustand (grün = zuletzt zugestellt mit Zeit, rot = Fehler mit Meldung), welche Anlässe er bekommt (antippen schaltet), Testen, Entfernen. Fehlerhafte Kanäle stehen oben mit „Testen“.
- **Zeiten je Kanal:** z. B. Ansagen nur 8–21 Uhr – außerhalb bekommt der Kanal nur Wichtiges. **Ansagen nur, wenn jemand zu Hause ist** (Standard an).
- **Bündeln je Kanal:** Kommen binnen 5 Min. mehrere Meldungen, geht die erste sofort, die weiteren zusammen als „Hauswerk: 3 Meldungen“. Wichtiges nie gebündelt.
- **Verlauf:** heute gesendet · zurückgehalten · nur Protokoll · nicht zugestellt, die letzten 10 Nachrichten mit Ergebnis und Sprung ins Protokoll. Zustand und Verlauf überstehen Neustarts.

## 0.60.0 – 2026-11-20

### Neu
- **„?“ oben rechts erklärt alle Symbole und Farben** (am Computer auch mit der Taste `?`): die Farbsprache und alle Zeichen aus Heizwerk, Lüften, Rollwerk und Kraftwerk mit kurzer Erklärung – z. B. Kamin an / „?“ / Nachwärme, Lüften läuft, Fenster schließen, Sturm, Tür offen, von Hand, Ende wird geprüft. Das Modul, in dem du gerade bist, steht zuerst; mit Suchfeld.

### Geändert – einheitliche Farbsprache
- Grün = läuft wie gewollt · Orange = Wärme (heizt, Beschattung, Kamin) · Gelb = Sonne und Hinweise · Türkis = Fenster und Lüften · Hellblau = kühl, Frost, Gerät läuft · Violett = von Hand · Rot = Achtung · Grau = Ruhe/aus.
- Angeglichen: „von Hand“ überall im selben Violett (Heizwerk, Rollwerk, Protokoll), gekippte Fenster in Rollwerk und „Jetzt lüften“ türkis wie die Fenster in Heizwerk, „Gerät läuft“ hellblau.

## 0.59.0 – 2026-11-20

### Neu – Heizwerk: Kamin im Raum
- **„Kamin im Raum vorhanden“** (Raum › Geräte › Kamin). Vorhanden heißt nicht in Betrieb: Wird ein solcher Raum in 30 Min. um mindestens 0,4 °C wärmer, **ohne dass geheizt wird** (auch keine Restwärme – Heizkörper 20 Min., Fußbodenheizung 3 Std.), zeigt die Raumkachel ein Kamin-Symbol mit „?“: „Wärmer ohne Heizung – vielleicht der Kamin, die Sonne oder Kochen. Sicher ist das nicht.“
- **Signal „Kamin in Betrieb“ (optional):** Schalter, Binärsensor oder Steckdose (an = brennt), Temperaturfühler am Ofen/Rohr (ab 50 °C) oder Leistung eines Gebläses. Dann ist die Aussage sicher („Kamin an laut Signal“); meldet das Signal „aus“, gilt ein Anstieg als andere Wärmequelle.
- **Von Hand:** „Kamin an / aus“ im Schnellmenü der Raumkachel – endet spätestens nach 8 Stunden von selbst. Darf jeder (wie Temperatur von Hand).
- **Bewertung unverfälscht:** Solange der Kamin an ist, die Temperatur ohne Heizung steigt oder der Raum danach noch wärmer als gewollt ist (Nachwärme, bis höchstens 0,3 °C über Soll bzw. 3 Std.), zählt die Zeit weder für „Komfort erreicht“ noch „überheizt“ oder „Ventil ganz offen“. Aufheizmessungen in dieser Zeit – oder in Kamin-Räumen deutlich schneller als gelernt – werden verworfen und nicht ins Vorheizen übernommen (steht im Protokoll).
- **Bericht › Heizleistung:** „Kamin u. Ä. – x h herausgerechnet“ je Raum.

## 0.58.0 – 2026-11-20

### Neu
- **Benachrichtigungen über mehrere Kanäle – gemeinsam für Heizwerk, Rollwerk und Kraftwerk** (Hauswerk › Benachrichtigungen). Angeboten wird, was in Home Assistant eingerichtet ist, nach Art sortiert: Home-Assistant-App, Pushover, Telegram, E-Mail, Benachrichtigungs-Entitäten (z. B. Anzeige am Tablet), Sprachassistenten, **Ansagen über Lautsprecher** (Sprachdienst + Lautsprecher frei kombinierbar), Mitteilung in Home Assistant und weitere Dienste. Nicht erreichbare Kanäle sind nicht wählbar und werden beim Senden übersprungen (Protokoll).
- **Je Anlass eigene Kanäle**: z. B. „Fenster schließen“ als Ansage im Wohnzimmer, Frost nur aufs Handy. Ohne eigene Auswahl gelten die Standard-Kanäle. Aus / Protokoll / Normal / Wichtig je Anlass wie bisher.
- **Testnachricht an die Auswahl** – mit Ergebnis je Kanal („nicht zugestellt: …“).
- **Fertigmeldung von Waschmaschine & Trockner** nutzt dieselbe Kanalauswahl (inkl. Ansage). Weiterhin je Durchlauf und Kanal höchstens einmal, auch nach Neustart.

### Geändert
- **Schutz vor doppelten Meldungen**: dieselbe Nachricht an denselben Kanal kommt innerhalb von 2 Minuten nur einmal (z. B. nach Neuladen). Ansagen in der Ruhezeit nur bei „Wichtig“.
- Bisherige Auswahl (Apps und „Auch in Home Assistant“, auch je Gerät) wird automatisch übernommen.

## 0.57.1 – 2026-11-20

### Geändert
- **Rollwerk: Beschattung in der Tagesleiste nur, wenn sie heute wirklich zu erwarten ist** – sie läuft gerade, oder Außentemperatur (wie bei „Beschattung ab“) und Wetter passen: Wetterlage der Tagesvorhersage (sonst die aktuelle) sonnig oder teils bewölkt bzw. die Wetter-Bedingung des Profils. Bei Regen oder Bewölkung bleibt der orange Abschnitt weg, ebenso „Beschattung ab“ und „Als Nächstes: Beschattung“. In den Profil-Einstellungen zeigt die Leiste weiter, wann Beschattung möglich wäre.

## 0.57.0 – 2026-11-20

### Neu (Rollwerk-Kacheln)
- **Öffnet / Schließt (und Stufe 1) je Rollladen mit Uhrzeit**, z. B. „Schließt 16:42 Uhr“. Berechnet aus dem Standort und der Zeitzone von Home Assistant und dem Sonnenstand des Tages – auf die Minute genau (Sonnenbahn mit Halbierungssuche statt 10-Minuten-Raster). Es gilt dieselbe Entscheidung wie in der Steuerung:
  - eingestellte Sonnenhöhe: Öffnen bei **aufsteigender**, Schließen bei **absteigender** Sonne, inklusive „Sonnenhöhe Dauer“,
  - Zeitfenster früheste/späteste Zeit (Werktag/frei – auch für morgen über den Arbeitstage-Kalender), zwei Stufen, ohne Zeitsteuerung nur die Sonne,
  - Sperren: Automatik aus, Pause-Schalter, Sturm, Erzwingen; heute zusätzlich „niemand zu Hause – bleibt zu“ und „Bewohner schläft“.
- Ist die Fahrt heute schon passiert oder die Zeit vorbei, steht der Zeitpunkt von morgen da („Öffnet morgen“). Hängt der Zeitpunkt (auch) von der Helligkeit ab oder ist er nicht berechenbar (z. B. Sonne erreicht die Höhe nie, Kalender-Zeiten für morgen), steht „–“ statt einer erfundenen Uhrzeit. Neu berechnet bei Tageswechsel und jeder Profil-Änderung. Tagesleiste und „Als Nächstes“ nutzen dieselben Zeiten.

### Geändert
- **„Beschattung ab …“ nur bei passender Außentemperatur:** erscheint nur, wenn die Temperaturbedingung des Profils (Außentemperatur bzw. Vorhersage, mit Abstand/Hysterese bei laufender Beschattung) gerade erfüllt ist; ohne gültigen Messwert nie. Das abendliche Schließen hängt davon nicht ab.

## 0.56.1 – 2026-11-20

### Behoben
- Korrektur-Knöpfe der Fertigerkennung („Gesehen“, „Läuft noch“ …) hätten in Home Assistant einen Fehler gemeldet (Feldname kollidierte mit der Nachrichtennummer).
- „Aus dem Verlauf lernen“: Recorder als Abhängigkeit eingetragen (hassfest).

## 0.56.0 – 2026-11-20

### Neu – Kraftwerk: lernende Fertigerkennung
- **Kraftwerk › Geräte:** Waschmaschine, Trockner, Geschirrspüler oder ein anderes Gerät melden, wenn sie fertig sind – erkannt am Stromverbrauch einer Mess-Steckdose, direkt in Home Assistant (das Dashboard muss nicht offen sein).
- **Einrichtung je Gerät:** Name, Gerätetyp, Leistungssensor (W, kW oder mW; passende Steckdosen werden vorgeschlagen), optional Türkontakt und ein Status-Sensor des Geräts (z. B. „fertig“), Kanäle für die Meldung (Apps, Mitteilung in Home Assistant, „Wichtig“).
- **Zustände:** Lernphase · Bereit · Läuft (mit Restzeit aus den gelernten Durchläufen) · Ende wird geprüft (mit „x von y Min. Ruhe“) · Fertig. Dazu Zeile in der Kopfkachel, Hinweis unter der Glocke und im Bildschirmschoner.
- **Lernen aus beobachteten Durchläufen, je Gerät getrennt und dauerhaft gespeichert:** typische Dauer, alle Ruhephasen mitten im Programm (Einweichen, Pumpenpausen), Leistung „aktiv“ gegenüber Ruhe/Anzeige, Nachlauf (Knitterschutz-Spitzen, Anzeige, Standby) und Messabstand. Die Wartezeit bis „fertig“ richtet sich nach der längsten gelernten Pause; deutlich vor der üblichen Dauer wird länger geprüft. Unter „Was Kraftwerk gelernt hat“ steht alles nachvollziehbar mit den letzten Durchläufen.
- **Korrektur:** „Läuft noch“ (die Ruhe war eine Pause – künftig länger prüfen), „Ist schon fertig“ (so viel Ruhe reicht – künftig kürzer), „Kein Durchlauf“ (höhere Mindestenergie), „Gesehen“. Dazu „Aus dem Verlauf lernen“ (spielt die letzten 10 Tage nach, ohne Meldungen) und „Neu lernen“.
- **Fertigmeldung:** je Durchlauf und Kanal höchstens einmal – vor dem Senden gespeichert, damit Neustarts, Neuladen oder Verbindungsabbrüche keine Doppel auslösen. Fehlende Messwerte (nicht erreichbar, Neustart) zählen weder als Ruhe noch als Ende. Kurze Spitzen im Nachlauf starten keinen neuen Durchlauf.

## 0.55.1 – 2026-11-20

### Geändert (Rollwerk-Kacheln)
- **„Sonne aufs Fenster“ nur, wenn die Sonne wirklich scheint:** Neben der Richtung zählt jetzt der Helligkeitssensor des Profils (ab der Grenze „Beschattung endet“) bzw. ohne Sensor die Wetterlage (sonnig oder teils bewölkt).
- Fenster erscheinen in der Info-Zeile nur noch, wenn sie offen bzw. gekippt sind („Fenster zu“ entfällt).
- Die Tagesleiste in den Kacheln ist dicker.

## 0.55.0 – 2026-11-18

### Neu – Lüften in Heizwerk
- **Seite „Lüften“** (Heizwerk › Lüften): je Raum Empfehlung oder laufende Lüftung, Luftfeuchte mit Grenze, Schimmel-Ampel, CO₂, zuletzt gelüftet und die Bilanz der letzten 7 Tage. Oben der Richtwert fürs Stoßlüften bei der aktuellen Außentemperatur.
- **Lüftdauer nach Wetter:** „Jetzt 10 Min. stoßlüften“ – unter 0 °C 5 Min., bis 10 °C 10 Min., bis 15 °C 15 Min., darüber 25 Min.
- **Lüft-Timer mit Ende:** Bei offenem Fenster zeigt die Raumkachel einen Countdown („4/10 Min.“). Ist genug gelüftet – Zeit um, Feuchte deutlich gesunken oder Raum 3 °C kühler –, kommt **„Fenster schließen“** unter der Glocke, groß im Bildschirmschoner und auf Wunsch aufs Handy (Standard: an).
- **Schimmel-Ampel:** schätzt die Feuchte an der kühlsten Stelle der Außenwand (Temperaturfaktor 0,7 nach DIN 4108-2) – ab 70 % gelb, ab 80 % rot mit Hinweis.
- **Anlässe:** feucht, Schimmelgefahr, Feuchte steigt schnell (Duschen, Kochen), CO₂ über der Grenze (Räume mit CO₂-Sensor, Standard 1000 ppm), **morgens lüften** in Schlaf- und Kinderzimmern (Uhrzeit wählbar, Standard aus).
- **Dauerkippen erkennen:** In der Heizzeit nach 30 Min. offen: „Kippen kostet Wärme“ mit geschätztem Wärmeverlust in kWh.
- **Sommer: kühlen** – in der Sommerpause „Fenster auf“, wenn es draußen mindestens 2 °C kühler ist (ab 23 °C drinnen), und „Fenster schließen“, sobald es draußen wärmer ist.
- **Grenzen je Raumart:** Bad 70 %, Schlaf- und Kinderzimmer 60 %, sonst der allgemeine Wert – je Raum änderbar (Raum › Geräte › Lüften: Raumart, Grenze, morgens lüften, CO₂-Sensor). Der Raum-Assistent merkt sich die Raumart.
- **Anzeige:** Symbol mit Dauer bzw. Countdown in der Raumkachel (detailliert und kompakt), Zeile in der Kopfkachel, **Bericht › Lüften · 7 Tage** (wie oft, wie lange, Feuchte-Rückgang, Wärme), neues **Widget „Lüften“**.
- Nachrichten „Lüften empfohlen“ (Standard aus) und „Fenster schließen“ unter Benachrichtigungen bzw. Lüften & Schimmelschutz.

## 0.54.1 – 2026-11-18

### Behoben
- **„Hell“ blieb dunkel** (bzw. „Dunkel“ hell), wenn Home Assistant auf dem Gerät anders eingestellt ist – z. B. ein Tablet im Dunkelmodus. Hauswerk nahm die Farben von Home Assistant. Weicht die Wahl unter Darstellung bzw. Tabletmodus von Home Assistant ab, gelten jetzt Hauswerks eigene helle bzw. dunkle Farben.

## 0.54.0 – 2026-11-18

### Neu (Rollwerk-Kacheln)
- **Fenster-Grafik mit Ziel:** Die Kachel zeigt die Stellung als kleines Fenster; weicht die Automatik ab (z. B. von Hand verstellt), markiert eine gestrichelte Linie, wohin sie fahren würde.
- **Info-Zeile**, wichtigstes zuerst:
  - Gerät – nur wenn auffällig: Batterie schwach, Funk schwach,
  - Fenster und Raum aus Heizwerk: „gekippt seit 12 Min. · 20,2 °C“, „Fenster zu · 21,4 °C“,
  - Sonne: „Sonne aufs Fenster“ (Fensterrichtung des Profils) bzw. „Beschattung ab 14:20“,
  - letzte Fahrt mit Grund: „07:15 ↑ · Morgens öffnen“, „09:40 → 40 % · von Hand“ (übersteht Neustarts),
  - Lamellen bei Raffstores,
  - Profil.
- **Tabletmodus:** Die Info-Zeile steht in der Zeile der Knöpfe statt „Behanghöhe“ – die Kacheln bleiben gleich groß; was nicht passt, blendet aus.
- **Kompakte Kachel:** zusätzlich die nächste Fahrt („16:50 ↓“) in derselben Zeile.

### Behoben
- Über Rollladen-Kacheln stand teils eine Zahl („1“, „2“) statt nichts.
- **„Hauswerk als Startseite“ ließ sich nicht anhaken** – der Haken war nur Anzeige. Jetzt setzt ein Tipp Hauswerk als Startseite für dich (alle deine Geräte), ein weiterer hebt es auf.

## 0.53.0 – 2026-11-18

### Neu
- **Hauswerk als Dashboard** – wie andere Integrationen (z. B. Raumklima) mit einem kurzen Code: In einem Dashboard im Rohkonfigurations-Editor
  ```yaml
  strategy:
    type: custom:hauswerk
  ```
  eintragen – dann zeigt das Dashboard Hauswerk ganzseitig. So steht Hauswerk unter Einstellungen › Dashboards in der Liste und lässt sich dort wie jedes Dashboard **als Standard festlegen** oder im Profil wählen.
- **„Hauswerk-Dashboard anlegen“** unter Darstellung › Startseite von Home Assistant erledigt das mit einem Tipp (Admin).
- Zusätzlich gibt es die Karte `custom:hauswerk-card` für eigene Dashboards (am besten in einer Ansicht vom Typ „Panel“).

## 0.52.1 – 2026-11-18

### Geändert
- **Bildschirmschoner:** Hinweise (z. B. „Fenster offen – es regnet“) und Termine in kleinerer Schrift. Termine zeigen ihr Symbol (Müll je Abfallart in eigener Farbe).
- Heißen Fensterkontakt und Raum gleich, steht der Name nur einmal da (statt „Großes Bad · Großes Bad“).

## 0.52.0 – 2026-11-18

### Neu
- **Hauswerk als Startseite von Home Assistant** (Darstellung › Startseite von Home Assistant): Home Assistant bietet beim Standard-Dashboard nur eigene Dashboards an, Hauswerk ist ein eigenes Panel. Jetzt lässt es sich trotzdem festlegen – **für mich** (alle meine Geräte), **für alle Benutzer** (Admin) oder **nur dieses Gerät**. Nochmal tippen hebt es auf.
- **Müllabholung** als eigener Bereich unter Hauswerk › Kalender:
  - eigene Abfuhr-Kalender (z. B. Waste Collection Schedule) – werden beim Update erkannt und aus den Terminen genommen,
  - **Erinnerung am Vorabend** ab 17, 18, 19 oder 20 Uhr: „Morgen Müllabfuhr: Restabfall“ unter der Glocke und groß im Bildschirmschoner, bis zur Abholung am Vormittag,
  - **Nachricht aufs Handy** am Vorabend (Aus · Protokoll · Normal · Wichtig), einmal je Abholtag,
  - **Abfallarten ab- und anwählen** (z. B. Sperrmüll nur auf Anmeldung),
  - die nächsten Abholungen mit Symbol und Farbe je Abfallart.
- **Standard-Kalender** (z. B. Familie) unter Termine: steht in Bildschirmschoner und Widgets zuerst; darunter weitere Kalender.

## 0.51.0 – 2026-11-18

### Neu
- **Kalender zentral** unter Hauswerk › Einstellungen › **Kalender** – für alle Module:
  - **Arbeitstage-Kalender** der Integration „Arbeitstag“ (Workday): Jeder Arbeitstag ist dort ein Termin. Fehlt er an einem Werktag (Feiertag, Brückentag), gelten die Zeiten von Samstag bzw. Sonntag. Anders als der Sensor kennt der Kalender auch die **nächsten Tage**. Ist bisher nur der Arbeitstag-Sensor gewählt, übernimmt Hauswerk den Kalender derselben Integration automatisch (steht im Protokoll). Das Fenster zeigt die freien Werktage der nächsten zwei Wochen.
  - **Urlaub**: Verweis auf die Urlaub-Einstellungen (Zeitraum oder Kalender).
  - **Termine** (z. B. Müllabfuhr, Familie): für den Bildschirmschoner und die Widgets „Termine“ und „Nächste Ereignisse“. Die bisherigen Bildschirmschoner-Kalender werden übernommen.
- **Heizwerk** richtet sich nach dem Arbeitstage-Kalender: an freien Werktagen Heizpläne wie am Wochenende. Auch die Vorschau („Komfort ab morgen 09:00“), der Tagesplan-Streifen und die Kopfkachel wissen vorher Bescheid; am freien Tag steht „heute frei, wie Sonntag“ am Plan.
- **Rollwerk** nimmt ihn fürs Öffnen (heute frei?) und abends fürs Schließen (morgen frei?) – ohne eigenen Sensor „Arbeitstag morgen“ im Profil. Ein eigener Sensor im Profil hat weiter Vorrang.

### Geändert
- Feiertage stehen nicht mehr unter Anwesenheit, sondern unter Kalender. Der Arbeitstag-Sensor bleibt als Ersatz, wenn kein Kalender gewählt oder er nicht lesbar ist.

## 0.50.1 – 2026-11-18

### Verbessert
- **Kopfkacheln im Modulthema** – Heizwerk orange, Rollwerk blau, Kraftwerk gelb wie die Modul-Logos: zarter Farbverlauf, Beschriftung, große Zahl und Werte in der Modulfarbe; der farbige Rand links zeigt weiter den Zustand. In Hell, Dunkel und im Tabletmodus.

## 0.50.0 – 2026-11-18

### Behoben
- **Tabletmodus erkennt Hell/Dunkel** – „Wie Home Assistant“ fragt das Gerät nach dem Dunkelmodus, und das meldet Fully meist nicht. Im Tabletmodus folgt Hell/Dunkel jetzt standardmäßig dem **Sonnenstand** (sun.sun: dunkel nach Sonnenuntergang, hell nach Sonnenaufgang); umstellbar je Tablet unter Darstellung › Tabletmodus (Nach Sonnenstand / Wie Darstellung / Hell / Dunkel).

### Neu
- Design **„Nach Sonnenstand“** auch für PC und Handy (Darstellung › Design).

## 0.49.1 – 2026-11-18

### Geändert
- **Kopfkacheln überall gleich groß** – auch in der normalen Ansicht (PC und Handy) haben Heizwerk, Rollwerk und Kraftwerk denselben Aufbau und dieselbe Höhe: oben Beschriftung und rechts kompakt Wetter, ↑/↓ „Alle“ bzw. „live“; darunter eine große Zahl (Ø-Temperatur, offene Rollläden, Hausverbrauch) mit dem Satz zum Stand; zwei Hinweiszeilen; eine Zeile mit Werten.

## 0.49.0 – 2026-11-18

### Verbessert
- **Panel lädt schneller:** Home Assistant liefert das Panel jetzt komprimiert aus (≈ 180 statt 715 KB) und der Browser behält es bis zum nächsten Update im Zwischenspeicher – besonders spürbar auf dem Tablet.
- **Nur ändern, was sich ändert:** Neue Werte (Temperaturen, Stellungen, Leistungen …) ändern nur die betroffenen Zahlen und Symbole, statt die ganze Seite neu aufzubauen. Bleibt alles gleich, passiert gar nichts. Weniger Ruckeln auf langsamen Tablets; Scrollstand, geöffnete Bereiche und Eingaben bleiben erhalten.
- **Umbenannte Entitäten werden übernommen:** Wird in Home Assistant die ID eines Thermostats, Sensors, Rollladens o. Ä. geändert, ersetzt Hauswerk sie überall – Räume, Heizpläne, Rollläden und Profile, Kraftwerk, Anwesenheit, Widgets – und lädt sich kurz neu. Im Protokoll steht „Entität umbenannt – übernommen“.
- **Sommerpause nach Tagesmittel:** Bei Saison „Nach Außentemperatur“ entscheidet jetzt standardmäßig das Mittel der letzten 24 Stunden (wählbar: Temperatur jetzt · Tagesmittel · Mittel 3 Tage). Einzelne warme Nachmittage oder kalte Morgen kippen die Saison nicht mehr – damit wird auch das Entkalken im Sommer verlässlich. Die Werte überstehen Neustarts; bis genug gesammelt sind (ca. 6 Stunden), gilt die Temperatur jetzt.

### Sicherheit
- **Einstellungen auch im Backend geschützt, Bedienen für alle:** Anwesenheit, Urlaub, Gäste, Party und Eco darf jetzt jeder angemeldete Benutzer schalten – alle anderen Einstellungen prüft der Server weiterhin auf Admin bzw. die Freigabe „Alle Benutzer dürfen ändern“. Damit ist ein eigener Tablet-Benutzer ohne Admin-Rechte sinnvoll: Er kann bedienen, aber nichts einstellen – auch nicht an Hauswerk vorbei. Unter Darstellung › Tabletmodus steht, ob das Tablet so angemeldet ist.

## 0.48.0 – 2026-11-18

### Neue Widgets
- **Lage:** der Stand jedes Moduls in einem Satz (wie die Kopfkacheln) mit Farbe für den Zustand und dem wichtigsten Hinweis – Tipp öffnet das Modul.
- **Nächste Ereignisse:** eine Zeitleiste aus Heizwechseln („08:00 Eco – Bad“), Rollladen-Fahrten („16:30 Rollläden: schließt – Küche …“) und Terminen.
- **Termine:** heute und morgen (groß: 7 Tage) aus gewählten Kalendern, Müll-Termine mit eigenem Symbol und Farbe (Rest, Bio, Papier, Gelb, Glas, Sperrmüll).
  Kalender je Widget wählbar; leer = die Kalender aus Darstellung › Tabletmodus.

### Verbessert
- **Werte und Shortcuts leer:** Vorschläge (z. B. Außentemperatur, Strom, Solar, Luftfeuchte bzw. Szenen und Skripte) mit „Übernehmen“, daneben „Selbst wählen“.
- **Rollläden:** statt drei Zahlenfeldern je Raum kleine Fenster mit Stellung (Rand farbig bei Beschattung, von Hand, Tür offen) und die nächste Fahrt; Tipp auf ein Fenster öffnet „Höhe einstellen“.
- **Heizwerk:** zeigt den Stand-Satz der Kopfkachel und den nächsten Wechsel statt eines eigenen Kurzurteils.
- **Energie (mittel):** Mini-Fluss Solar → Haus → Netz mit Pfeilen, darunter Akku und Tageswerte.
- **Wetter:** Regen-Hinweis aus der Stunden-Vorhersage, z. B. „ab 14 Uhr Regen“ bzw. „Regen bis etwa 16 Uhr“.
- Leere Widgets zeigen „Einrichten“ statt nur eines Hinweises.

## 0.47.1 – 2026-11-18

### Geändert
- **Widget Anwesenheit kompakter** (mittel und groß): Zu Hause · Abwesend · Urlaub und Gäste · Party · Eco stehen als kleine Symbol-Knöpfe in einer Zeile (am Handy in zwei), der Stand in einer Zeile (ganzer Text beim Antippen bzw. Darüberfahren), die Personen als Chips mit Bild, Name und „zu Hause“ bzw. Entfernung nebeneinander.

## 0.47.0 – 2026-11-18

### Geändert (Tabletmodus)
- **Kopfleisten schmal und überall gleich hoch** – so schmal wie die von Kraftwerk, unabhängig von der Seitengröße gleich groß beschriftet: Stand in einer Zeile, darunter bis zu zwei kurze Hinweise.
- **Kacheln in einem festen Raster mit 2 Reihen je Seite.** Räume (Heizwerk) und Rollläden (Rollwerk, detailliert) haben dieselbe Spaltenzahl und dieselben Proportionen; weitere Kacheln stehen auf Seite 2. Rollläden stehen dafür in einem gemeinsamen Raster, der Raum steht klein über dem Namen.

## 0.46.4 – 2026-11-18

### Geändert
- **Bildschirmschoner:** Die Zeile mit den Modulen (Logos, Symbole, Zahlen) ist kleiner, und die Hinweise darunter haben mehr Abstand.

## 0.46.3 – 2026-11-18

### Neu
- **Rollwerk: Detailliert / Kompakt** wie bei den Heizwerk-Räumen (je Gerät gemerkt). Kompakt: Name, Stellung als kleines Fenster mit Prozent, ein Symbol für Besonderes (Beschattung, von Hand, Tür offen, Sturm …) und ↑ ↓. Tipp auf die Kachel öffnet „Höhe einstellen“.

### Behoben
- **Tabletmodus: Räume fehlten bzw. wurden abgeschnitten** (z. B. Seite 1 leer, Seite 2 nur 3 von 5 Räumen). Ältere Tablet-Browser (Fully) können ein Kachel-Raster nicht auf zwei Seiten aufteilen. Kachel-Seiten (Start, Räume, Rollläden, Energie) werden jetzt reihenweise von Hauswerk selbst aufgeteilt – jede Kachel steht vollständig auf einer Seite.
- Raumnamen brachen in schmalen Kacheln mitten im Wort um („Wohnzimme-r“); jetzt rutscht stattdessen die Betriebsart in die nächste Zeile.

## 0.46.2 – 2026-11-17

### Geändert
- **Bildschirmschoner: Module als Symbole mit Zahlen.** Statt Sätzen („1 Raum heizt“, „Rollläden: 1 offen · 0 zu“, „Solar 0 W“) steht je Modul das Logo, dahinter Symbol + Zahl: Heizwerk (heizt, Fenster offen, niemand da), Rollwerk (offen, zu, beschattet, nächste Fahrt mit Uhrzeit, Richtung und Anzahl), Kraftwerk (Solar, Bezug/Einspeisung, Akku).

## 0.46.1 – 2026-11-17

### Geändert (Tabletmodus)
- **Kopfkacheln dezent:** schlichte Karte ohne Hintergrundbild, eine Zeile mit dem Stand, darunter höchstens zwei kleine Hinweise; Werte-Chips entfallen.
- **Einstellungsseiten auf einer Seite:** Heizwerk-, Rollwerk-, Kraftwerk- und Hauswerk-Einstellungen passen immer auf einen Bildschirm – bis zu drei Spalten, notfalls etwas kleiner.
- **Seitenwechsel reagiert sofort:** Die Seite wechselt schon während der Wischbewegung (nicht erst beim Loslassen) und springt ohne ruckelnde Animation, kurz eingeblendet. Die Punkte unten sind größer zum Antippen.

### Behoben
- Im Tabletmodus machte die Größe „Groß“ die Seiten kleiner statt größer.

## 0.46.0 – 2026-11-17

### Neu
- **Kopfkacheln der Module sagen, was gerade los ist.** Oben steht ein Satz zum Stand, der linke Rand zeigt den Zustand (grün = alles gut, orange = aktiv, türkis = lüftet, violett = von Hand, rot = Achtung, grau = Ruhe). Darunter bis zu drei Zeilen mit dem, was gerade zählt – antippen führt an die passende Stelle –, und nur die Werte, die dazu passen.
  - **Heizwerk:** z. B. „Küche 1,5 °C unter Soll – wird aufgeheizt“, „Alles im Plan – 2 Räume auf Komfort“, „Niemand zu Hause – höchstens 17 °C“. Zeilen: offene Fenster mit Pausendauer, Räume von Hand oder im Boost (bis wann), Kälteeinbruch, und der nächste Wechsel („Um 22:00 Eco in Wohnzimmer“, „morgen 05:30 Komfort in Bad (Vorheizen ab 05:00)“). Luftfeuchte erscheint nur, wenn sie auffällt.
  - **Rollwerk:** z. B. „Um 16:50 schließt – 3 Rollläden (in 25 Min.)“ oder „Sturm – alle Rollläden oben“. Zeilen: Beschattung mit Sonnenstand, von Hand verstellte Rollläden („Automatik wartet bis …“), offene Tür, Böen nahe der Sturmgrenze, Wochenend-Zeitplan.
  - **Kraftwerk (neu):** z. B. „1,7 kW Überschuss – gute Zeit für Waschmaschine & Co.“, „Solar deckt den Verbrauch“, „Bezug 380 W – nur Grundlast“. Zeilen: größter Verbraucher, Akku mit Laden/Entladen, „Heute 72 % selbst gedeckt, 13 kWh eingespeist“. Aktualisiert sich live.

## 0.45.0 – 2026-11-17

### Neu (Tabletmodus)
- **Eigene Startseite fürs Tablet:** Im Anpassen-Modus am Tablet „Eigene“ wählen – dann gelten dort eigene Widgets, Handy und PC bleiben unverändert. „Wie am Handy“ schaltet zurück.
- **Aufwecken bei Bewegung:** Unter Darstellung › Tabletmodus Bewegungsmelder (oder andere Schalter) wählen – sie wecken den Bildschirmschoner und halten den Bildschirm wach. In Fully weckt zusätzlich die Bewegungserkennung der Kamera.
- **Nachts:** abgedunkelt, schwarz mit kleiner Uhr oder Display aus (Fully); Nachtzeit einstellbar (Standard 22–6 Uhr). Nachts erscheinen nur Akutes und Neues.
- **Wichtiges groß im Bildschirmschoner:** Warnungen, Sturm und „Fenster offen – es regnet“ als große orangefarbene Hinweise. Ist eine neu, wird der Schoner hell – in Fully auch das Display, sogar wenn es nachts aus ist.
- **Mehr im Bildschirmschoner:** Wettervorhersage der nächsten Stunden, die nächsten Rollladen-Fahrten (gleiche Zeit zusammengefasst) und Termine von heute und morgen aus gewählten Kalendern (z. B. Müllabfuhr).
- **Tablet sperren:** Nur bedienen – Temperatur, Rollläden, Anwesenheit –, nichts einstellen. 3 Sekunden auf das Hauswerk-Logo drücken entsperrt für 10 Minuten.
- **Größe wirkt im Tablet:** „Kompakt · Normal · Groß“ unter Darstellung macht die Seiten im Tabletmodus spürbar kleiner bzw. größer.

## 0.44.2 – 2026-11-17

### Neu
- **Tabletmodus blendet die Seitenleiste von Home Assistant aus** – für mehr Platz und größere Kacheln. Über ☰ oben links lässt sie sich jederzeit kurz öffnen. Schaltest du den Tabletmodus aus, kommt sie so zurück, wie sie vorher war. Abschaltbar unter Darstellung › Tabletmodus › „Seitenleiste von Home Assistant ausblenden“. Gilt nur für diesen Browser (z. B. Fully), nicht für Handy oder PC.

## 0.44.1 – 2026-11-17

### Geändert
- **Tabletmodus: Kacheln größer und lesbar.** Bisher wurde verkleinert, bis alles auf eine Seite passte – mit vielen Widgets wurde die Schrift winzig, und die Bildschirmhöhe begrenzte die Größe. Jetzt geht Lesbarkeit vor: Eine Seite gibt es nur, wenn sie kaum kleiner ist; sonst wird größer dargestellt und auf eine zweite Seite zum Wischen verteilt. Die Größe richtet sich nach der Breite (bis 140 %).
- **Tabletmodus: Modul-Tasten oben.** Start, Heizwerk, Rollwerk und Kraftwerk bleiben oben wie gewohnt; unten steht nur noch die Unterleiste des Moduls (z. B. Räume · Bericht · Einstellungen) mit größeren Tasten.

## 0.44.0 – 2026-11-17

### Neu
- **Tabletmodus** für Wand-Tablets – je Gerät unter Einstellungen › Darstellung oder über die Adresse `…/hauswerk?tablet` (z. B. Start-Adresse in Fully Kiosk):
  - **Leisten unten:** Start, Heizwerk, Rollwerk, Kraftwerk und Einstellungen als große Tasten am unteren Rand, darüber die Unterleiste (z. B. Räume · Bericht · Einstellungen). Oben bleiben Titel, Wetter, Suche und Glocke.
  - **Kein Scrollen:** Jede Seite wird so groß wie möglich dargestellt und passt auf den Bildschirm; Listen (Einstellungen, Bericht, Protokoll, Heizpläne, Raum) stehen zweispaltig. Passt es nicht auf eine Seite, gibt es höchstens eine zweite – wischen oder die Punkte unten antippen. Rollläden-Räume stehen nebeneinander.
  - **Bildschirmschoner** nach 1, 2 (Standard), 5 oder 10 Minuten ohne Berührung: abgedunkelt mit großer Uhr, Datum, Wetter, kurzem Hausstand (heizt, Fenster offen, Rollläden, Solar, niemand zu Hause) und bis zu drei Hinweisen. Nachts (22–6 Uhr) noch dunkler, der Inhalt wandert jede Minute ein Stück gegen Einbrennen, neue Hinweise leuchten auf. Dabei geht es zurück zur Startseite, offene Fenster schließen sich. Antippen weckt auf, ohne etwas zu schalten.
  - **Fully Kiosk:** Mit eingeschalteter JavaScript-Schnittstelle dunkelt Hauswerk im Bildschirmschoner zusätzlich das Display ab (abschaltbar). Der Bildschirm bleibt an, wo der Browser es erlaubt.

## 0.43.1 – 2026-11-17

### Geändert
- **Rollwerk-Kacheln:** Ein Tipp auf die Kachel öffnet „Höhe einstellen“ (hoch, Stopp, runter und Zahnrad bleiben eigene Knöpfe). Die Behanghöhe steht nur noch als Info in der Kachel.
- **Behanghöhen im Pop-up fest:** Offen 100 %, Halb offen 50 %, Viertel offen 25 %, Geschlossen 0 % – nicht mehr aus den Profilen.

### Behoben
- **Kachel zeigte die Stellung verzögert:** Die Rollläden-Seite wartete auf die nächste Meldung von Rollwerk. Jetzt erscheint jede Stellung sofort, sobald Home Assistant sie meldet.

## 0.43.0 – 2026-11-17

### Neu
- **Rollwerk: Höhe einstellen im Pop-up.** Der Schieberegler in den Rollladen-Kacheln entfällt; dafür gibt es den Knopf **Höhe** (mit aktueller Stellung). Er öffnet ein Fenster mit:
  - einem **Rollladen zum Ziehen** – im Fenster nach oben oder unten ziehen, gefahren wird beim Loslassen (in 5-%-Schritten). Kleine Marken zeigen die Behanghöhen des Profils.
  - den **Behanghöhen aus dem Profil** als Knöpfe: Offen, Beschattung (und Beschattung 2), Abends Stufe 1, Lüften, Tür offen und Geschlossen – je nachdem, was im Profil eingeschaltet ist. Ein Tipp fährt dorthin.
  - hoch, Stopp und runter, der Stellung live sowie „Automatik übernimmt“, wenn von Hand verstellt.
  - einem Sprung zu Profil › Feinheiten, um die Behanghöhen zu ändern.

## 0.42.0 – 2026-11-17

### Neu
- **Experteneinstellungen je Modul:** Oben in den Einstellungen von Hauswerk, Heizwerk, Rollwerk und Kraftwerk gibt es jetzt je einen Haken **Experteneinstellungen**. Ohne Haken bleiben die Profi-Einstellungen dieses Moduls ausgeblendet:
  - **Hauswerk:** Funk-Auslastung
  - **Heizwerk:** Wärmeanforderung, Kalibrierung; im Raum-Dialog Regelung im Detail und Fenster-Feinheiten
  - **Rollwerk:** Nach Neustart; im Profil alle Einstellungen der Cover Control Automation
  - **Kraftwerk:** getrennte Einspeisung und Vorzeichen umdrehen (bleiben sichtbar, solange sie genutzt werden)
  
  Der Schalter „Experte“ im Raum-Dialog bzw. im Rollwerk-Profil ist derselbe wie der Haken des Moduls. Gemerkt wird er je Gerät; der bisherige gemeinsame Schalter gilt beim ersten Öffnen für Heizwerk und Rollwerk.

## 0.41.0 – 2026-11-17

### Neu
- **Abwesend im Tagesplan der Raumkachel:** Ist niemand zu Hause, zeigt der Streifen ab jetzt grau gestreift, wo der Plan abgesenkt wird – Antippen bzw. Darüberfahren nennt „Abwesend: 17 °C statt 23 °C“. Darunter steht die Einstellung, z. B. „Niemand da – höchstens 17 °C“, „… 2 °C kühler als geplant“ oder „… Thermostate aus“. Vorheizen entfällt, solange niemand da ist.

### Behoben
- **Abwesenheit griff nicht, wenn jemand in der Nähe war:** Wer näher als die Heimweg-Grenze war, galt als „auf dem Heimweg“ und damit als zu Hause – auch wenn er dort stand (z. B. Arbeit oder Einkauf um die Ecke). Heizwerk blieb dann auf Komfort. Jetzt zählt nur, wer **näher kommt**: laut Bewegungs-Sensor der Integration „Nähe“ („kommt näher“) oder, ohne ihn, wenn der Abstand in den letzten 15 Minuten kleiner wurde.

### Geändert
- **Heizwerk zeigt bei Abwesenheit immer „Abwesend“** statt Komfort oder Eco. Die Temperatur ist höchstens die Abwesend-Temperatur, aber nie wärmer als der Heizplan.

## 0.40.0 – 2026-11-17

### Verbessert
- **Protokoll sagt genau, was geändert wurde:**
  - Listen zeigen, was dazukam und was wegfiel – z. B. „Funktionen: + Beschattung, − Lüften“ statt „6 gewählt → 5 gewählt“.
  - Sensoren und Schalter erscheinen mit ihrem Namen statt der Entitäts-ID.
  - Jede Profil-Einstellung hat eine Bezeichnung; „N weitere Einstellungen“ gibt es nicht mehr.
  - Profil-Einträge nennen die betroffenen Rollläden („für Küche Tür“) statt „1 Rollläden“.
  - Allgemeine Einstellungen (Haus, Heizwerk, Rollwerk, Kraftwerk) zeigen alt → neu, z. B. „Rollwerk: Nach Neustart nie → immer“.
  - Sturmschutz und Automatik am Rollladen zeigen „an → aus“ statt „– → aus“.
- Speichern ohne Änderung erzeugt keinen Protokoll-Eintrag mehr („ohne Änderung“).

## 0.39.1 – 2026-11-17

### Behoben
- **Protokoll:** Die Modul-Symbole im Filter „Heizwerk & Haus · Rollwerk · Kraftwerk“ waren zu groß und überdeckten den Anfang der Beschriftung. Ein Klicktest prüft jetzt, dass Modul-Symbole nirgends über ihren Platz hinausragen.

## 0.39.0 – 2026-11-17

### Neu
- **Vorheizen im Tagesplan der Raumkachel:** Vor jedem Komfort-Beginn zeigt der Streifen die Vorheizzeit gestreift in der Farbe der Zieltemperatur – in der detaillierten und der kompakten Kachel. Die Länge ist die, mit der Heizwerk gerade rechnet: feste Zeit (mit Wetter-Faktor) oder gelernt aus der Aufheizgeschwindigkeit. Antippen bzw. Darüberfahren zeigt „Vorheizen ab 05:25 (35 Min.) für 21 °C um 06:00“; die detaillierte Kachel nennt darunter „Vorheizen … Min. vorher“.

## 0.38.0 – 2026-11-17

### Neu
- **Hauswerk einrichten** – ein Assistent für alles: Personen, Wetter, Räume (mit dem Raum-Assistenten, Bereiche mit Thermostat werden vorgeschlagen), Rollläden (mit dem Rollladen-Assistenten) und Energie (erkannte Sensoren übernehmen). Nach jedem Unter-Assistenten geht es an derselben Stelle weiter; jeder Schritt lässt sich überspringen. Solange etwas fehlt, zeigt die Startseite „Hauswerk einrichten – x von 5 erledigt“ (ausblendbar); jederzeit unter Hauswerk › Einstellungen › Einrichtung.
- **Suche über alles** (Lupe oben, am Computer auch `/` oder Strg+K): Seiten, Räume, Geräte der Räume, Heizpläne, Rollläden, Profile, Verbraucher und alle Einstellungen aller Module – Umlaute egal, bester Treffer zuerst; dazu „… im Protokoll suchen“.
- **Startseite: Widgets ziehen** – im Anpassen-Modus am Griff ziehen (Maus und Finger), die Reihenfolge wird beim Loslassen gespeichert. Am Handy entfallen dafür die Pfeile.
- **Vorschau beim Hinzufügen:** Ein Tipp auf ein Widget zeigt es mit deinen Daten, in klein, mittel oder groß – erst „Hinzufügen“ legt es an, in der gewählten Größe.

### Geändert
- **Rollwerk: gekippte Fenster lüften jetzt in jedem Profil.** Seit 0.29 kommen die Fensterkontakte automatisch aus Heizwerk, das Lüften war aber standardmäßig aus – ein gekipptes Fenster wurde abends ganz zugefahren. Beim Update wird „Fenster gekippt: lüften“ in allen Profilen eingeschaltet (steht im Protokoll); abschalten je Profil unter Fenster & Lüften.

### Behoben
- **Aussperrschutz auch beim Erzwingen:** „Erzwingen: zu / lüften / Beschattung“ fuhr einen Rollladen trotz offener Tür herunter. Jetzt bleibt er bei offener Tür oben, bis sie zu ist.

## 0.37.0 – 2026-11-16

### Neu
- **Fehler sichtbar statt leerer Seite:** Bricht eine Seite, ein Fenster, der Raum-Dialog oder ein Widget ab, erscheint „Hier ist etwas schiefgelaufen“ mit der Fehlermeldung, **Diagnose kopieren** (Version, Seite, Fehler, Browser – in der App ohne Zwischenablage zum Markieren), **Neu laden** und **Zur Startseite**. Schlägt ein Knopf fehl, sagt eine Meldung „Das hat nicht geklappt: …“. Jeder Panel-Fehler steht zusätzlich im Protokoll von Home Assistant (Einstellungen › System › Protokolle, `custom_components.hauswerk.panel`). Die Regelung läuft davon unberührt weiter.

### Behoben
- **Kraftwerk:** Die Fenster Netz, Batterie und Hausverbrauch ließen sich nicht öffnen, sobald dort ein Sensor gewählt war. Gefunden von den neuen Klicktests.

### Intern
- **Panel-Klicktests bei jeder Version** (GitHub „Prüfen“ › Panel-Klicktests): öffnen im Browser jede Seite über ihre Adresse, jedes Widget in jeder Größe, „Widget hinzufügen“ für jedes Widget, jedes Einstellungs-Fenster aller Module (mit Ändern und Speichern), Räume, Rollwerk-Profile und -Rollläden, den Rollladen-Assistenten und Kraftwerk. Alles, was das Panel dabei an Home Assistant schickt, wird gegen die echten Prüfregeln des Backends getestet – so wären die Fehler aus 0.34.1 und 0.34.2 vor dem Release aufgefallen.

## 0.36.0 – 2026-11-16

### Neu
- **Kraftwerk › Verbraucher mit eigenem Namen:** Unter Einstellungen › Verbraucher lässt sich jedem Verbraucher ein Name geben (leer = Name aus Home Assistant).
- **Symbol nach dem Namen:** Kraftwerk wählt das Symbol passend zum Namen – z. B. Wärmepumpe, Wallbox/E-Auto, Waschmaschine, Trockner, Spülmaschine, Kühlschrank, Herd, Backofen, Heizstab/Boiler, Klima, Pool/Pumpe, Fernseher, Server, Router, Computer, Licht. Das Symbol ändert sich schon beim Tippen und erscheint unter „Verbraucher jetzt“.

## 0.35.0 – 2026-11-16

### Neu
- **Profilname im Assistenten:** Bei „Rollladen hinzufügen“ › Profil › „Neues Profil“ lässt sich der Name direkt eingeben (vorgeschlagen aus Raum und Richtung, z. B. „Schlafzimmer Süd“).
- **Profile umbenennen:** Jedes Profil – auch „Standard“ – hat oben im Profil-Dialog das Feld **Name des Profils**, in jedem Abschnitt sichtbar. Die Umbenennung steht im Protokoll (Name alt → neu); die Rollläden behalten ihr Profil.
- Zwei Profile mit gleichem Namen werden verhindert.

## 0.34.2 – 2026-11-16

### Behoben
- **Kraftwerk ließ sich nicht öffnen:** Ein Tipp auf Kraftwerk (Reiter, untere Leiste oder Widget) sprang sofort zur Startseite zurück, weil die Adresse `/hauswerk/kraftwerk/…` nicht erkannt wurde. Jetzt werden die Unterseiten aller Module über ihre Adresse gefunden.

## 0.34.1 – 2026-11-16

### Behoben
- **Widgets hinzufügen schlug fehl** („Ungültiger Wert bei start_widgets…type“): Die neuen Widgets Rollläden, Nächste Fahrten, Heizleistung, Hinweise und Energie wurden beim Speichern der Startseite abgelehnt. Ein Test prüft jetzt, dass jedes Widget des Panels gespeichert werden darf.

## 0.34.0 – 2026-11-16

### Neu
- **Modul Kraftwerk** – Energie im Haus, neben Heizwerk und Rollwerk (eigener Reiter, eigenes Symbol):
  - **Energiefluss live:** Solar, Netz, Batterie und Haus mit animierten Linien – wer wen gerade versorgt, Bezug oder Einspeisung, Laden oder Entladen mit Ladestand, Anteil selbst gedeckt.
  - **Verbraucher jetzt:** z. B. Wärmepumpe, Wallbox, Waschmaschine mit Anteil am Hausverbrauch, Rest als „Sonstiges“.
  - **Heute und Verlauf** (Heute, 7 Tage, 30 Tage, 12 Monate): erzeugt, verbraucht, Netzbezug, eingespeist, Batterie, Eigenverbrauch, Autarkie und Kosten; Balken je Stunde/Tag/Monat.
  - **Nichts doppelt:** Zähler (kWh) und Preise kommen aus dem Energie-Dashboard von Home Assistant. In Kraftwerk werden nur die Leistungs-Sensoren (W/kW) gewählt – **„Automatisch erkennen“** schlägt sie vor.
  - Vorzeichen von Netz und Batterie umkehrbar; Einspeisung auch als eigener Sensor.
- **Widget „Energie“** für die Startseite (klein, mittel, groß mit Energiefluss).
- Kraftwerk im Protokoll (Filter „Kraftwerk“), unter Einstellungen › Module, in der unteren Leiste am Handy und als Hinweis, wenn ein Sensor nicht erreichbar ist.

## 0.33.0 – 2026-11-16

### Neu
Vier neue Widgets für die Startseite (Startseite › Anpassen › „+“), je in klein, mittel und groß:
- **Rollläden:** wie viele offen, zu und beschattet; „Alle hoch“ / „Alle runter“; von Hand verstellte Rollläden mit „Automatik“ zum Zurückgeben. Groß: alle Rollläden mit Stellung und Grund.
- **Nächste Fahrten:** die nächsten Fahrten heute mit Uhrzeit und betroffenen Rollläden, darüber die Tagesleiste. Groß: eine Tagesleiste je Profil.
- **Heizleistung:** Räume mit „Reicht nicht“, „Messung prüfen“ oder „Knapp“ aus dem Bericht (14 Tage). Groß: alle Räume mit Urteil und wichtigstem Hinweis.
- **Hinweise:** der Inhalt der Glocke, jeder Hinweis führt zur passenden Stelle. Steht das Widget auf der Startseite, entfällt der gelbe Hinweis-Streifen darüber.

## 0.32.1 – 2026-11-16

- Heizwerk: Die Statusleiste (heizen, Fenster, Anwesenheit, Außen, Hinweise) über Bericht, Heizplänen und Einstellungen entfällt. Hinweise bleiben über die Glocke oben erreichbar.

## 0.32.0 – 2026-11-16

### Neu
- **Bericht: Heizleistung je Raum.** Für jeden Raum gibt es ein Urteil – **Passt**, **Reserve**, **Knapp**, **Reicht nicht**, **Messung prüfen** oder **Zu wenig Daten**.
  - **Kennzahlen:** Komfort erreicht (Anteil der Komfortzeit höchstens 0,5 °C unter Soll), Ø Abweichung vom Soll, Ø Ventilöffnung und Anteil „ganz auf“, gelernte Aufheizgeschwindigkeit, überheizt sowie kalte gegen milde Tage.
  - **Hinweise mit Ursachen und Tipps:**
    - Heizkörper zu klein / Vorlauf zu niedrig / Luft / hydraulischer Abgleich
    - Thermostat misst zu warm (Raumsensor, Kalibrierung)
    - Heizkurve bei Frost zu flach
    - Reserve für niedrigere Vorlauftemperatur
    - oft überheizt, heizt langsam auf, viel gelüftet
  - Räume mit Handlungsbedarf stehen oben, mit Sprung zu „Raum einstellen“.
- Für die Analyse sammelt Heizwerk ab jetzt zusätzlich je Minute: Komfort erreicht, Abweichung vom Soll, überheizt, Ventil ganz offen und Außentemperatur. Die Einschätzung wird nach einigen Tagen aussagekräftig.

### Behoben
- Lange Raumnamen in der Ventil-Wärmekarte wurden abgeschnitten.

## 0.31.1 – 2026-11-16

### Behoben
- **Rollläden fuhren nach einem Neustart von Home Assistant hoch.** Zwei Ursachen:
  - War ein Rollladen beim Start noch nicht erreichbar (die Integration lädt später), fuhr Rollwerk ihn beim ersten Wert sofort.
  - Wartezeiten wie „Sonne mindestens 30 s unter …“ begannen nach dem Neustart neu – in der Zwischenzeit galt abends „noch Tag“, also offen.
  
  Jetzt übernimmt Rollwerk nach dem Start bei jedem Rollladen zuerst nur den Stand, sobald er erreichbar ist. In den ersten 3 Minuten gelten Wartezeiten sofort. Der Tagesstand (heute schon geöffnet/geschlossen, Stufe 1, Beschattung) übersteht den Neustart. Gefahren wird erst beim nächsten echten Wechsel – oder wie unter „Nach Neustart“ eingestellt.

## 0.31.0 – 2026-11-16

### Neu
- **Sonnenschutz-Empfehlung je Himmelsrichtung:** Sobald die Fensterrichtung gewählt ist, zeigt das Profil eine Empfehlung mit Begründung – Sonnenbereich, Sonnenhöhe von/bis, ab welcher Außentemperatur und auf wie viel % (z. B. West: ab 3° Höhe, ab 20 °C, auf 15 %; Süd: 25–65°, ab 21 °C, auf 25 %; Nord: meist nicht nötig). „Empfehlung übernehmen“ setzt alle Werte; im Satz steht neben abweichenden Werten „empfohlen …“. Bei der ersten Wahl der Richtung und im Assistenten werden die Werte gleich übernommen.
- **Rollwerk im Protokoll:**
  - Jede Fahrt steht unter der neuen Kategorie **„Rollläden“** – mit Grund und vorheriger Stellung.
  - Ebenso: Übersteuerungen von Hand, „Automatik wartet“ und der Sturmschutz.
  - **Profil-Änderungen** stehen mit Vorher → Nachher (z. B. „Beschatten ab außen 22 °C → 24 °C“) und Benutzer.
  - **Rollladen-Änderungen** (Profil, Kontakte, Automatik, Raum) ebenso.
  - Einträge sind dem Heizwerk-Raum des Rollladens zugeordnet.
  - Neuer Filter **Alles · Heizwerk & Haus · Rollwerk**; Rollwerk › Einstellungen › Protokoll öffnet direkt die Rollwerk-Einträge.

## 0.30.1 – 2026-11-16

### Geändert
- **„Verhalten“ heißt wieder „Profil“** – in Einstellungen, Rollladen-Dialog, Assistent und Tagesleiste. Die Auswahl der CCA-Regeln unter Feinheiten heißt jetzt „Regeln im Detail“.
- **Profile löschen:** Jedes Profil lässt sich löschen – auch „Standard“, solange ein anderes bleibt. Der Papierkorb steht unten im Profil-Dialog; vor dem Löschen wählst du, welches Profil die betroffenen Rollläden bekommen.

## 0.30.0 – 2026-11-16

### Neu
- **Abends in zwei Stufen schließen** (Verhalten › Tagesablauf › Abends schließen › „In zwei Stufen“):
  - **Stufe 1** fährt auf eine eigene Stellung (z. B. 50 %), sobald die Sonne eine Himmelsrichtung erreicht (z. B. ab 250° = West), unter eine Höhe sinkt oder zu einer Uhrzeit.
  - **Stufe 2** fährt zur spätesten Zeit (Werktag / vor freiem Tag getrennt) ganz zu. Stufe 2 lässt sich abschalten – dann bleibt der Rollladen nachts auf Stufe 1.
  - Die Tagesleiste zeigt Stufe 1 mit Uhrzeit und Prozent, „Als Nächstes“ nennt sie ebenfalls.
- **Prozent direkt im Tagesablauf:** „Morgens öffnen auf … %“ und „Abends schließen auf … %“ lassen sich jetzt dort mit − / + einstellen (vorher nur unter Feinheiten). Unter Feinheiten stehen alle Stellungen (offen, zu, Stufe 1, Lüften, Beschattung) beisammen.

## 0.29.0 – 2026-11-16

### Neu
- **Rollladen kennt seinen Heizwerk-Raum:** Rollwerk findet den Raum über den Bereich in Home Assistant (Thermostat oder Fensterkontakt im selben Bereich, sonst gleicher Name); im Rollladen-Dialog lässt er sich auch fest wählen oder abschalten.
- **Kontakte aus Heizwerk:** Die Fensterkontakte des Raums gelten automatisch auch für den Rollladen – Türen als „ganz offen“ (nicht herunterfahren), Fenster als „gekippt“ (Lüftungsstellung). Eigene Kontakte am Rollladen sind nur noch nötig, wenn ein Kontakt fürs Heizen keine Rolle spielt; „Keine“ schaltet es ab.
- **Raumtemperatur aus Heizwerk** für den Sonnenschutz („innen wärmer als“), wenn kein eigener Sensor gewählt ist.
- Der Assistent „Rollladen hinzufügen“ übernimmt Kontakte und Raum aus Heizwerk, statt sie neu abzufragen.

## 0.28.0 – 2026-11-16

### Neu
- **Assistent „Rollladen hinzufügen“** (Rollwerk › Rollläden „+“ oder Einstellungen) in sechs Schritten:
  1. **Rollladen:** einen oder mehrere Rollläden wählen, nach Bereichen sortiert.
  2. **Richtung:** am Kompass antippen, wohin das Fenster zeigt.
  3. **Fenster:** Kontakte „ganz offen“ und „gekippt“; Kontakte im selben Bereich werden gefunden und vorausgewählt.
  4. **Raum:** Wohnraum, Schlafzimmer, Kinderzimmer oder Nebenraum; mit der Sonne oder nach Uhrzeit; Sonnenschutz ab °C.
  5. **Verhalten:** ein passendes vorhandenes wird vorgeschlagen, sonst ein neues aus den Antworten.
  6. **Fertig:** Zusammenfassung und hinzufügen.
- **Sonnenschutz in einem Satz:** „Beschatten, wenn die Sonne aufs Fenster nach Süd scheint, mindestens 25° hoch steht und es draußen wärmer als 24 °C ist. Der Rollladen fährt dann auf 25 % …“ – die Werte im Satz lassen sich direkt mit − und + ändern.

## 0.27.0 – 2026-11-16

### Neu
- **Rollwerk einfacher:** Ein „Profil“ heißt jetzt **Verhalten** und hat nur noch fünf Abschnitte:
  - **Tagesablauf:** nach Uhrzeit oder mit der Sonne
  - **Sonnenschutz**
  - **Fenster & Lüften**
  - **Ausnahmen**
  - **Feinheiten**
  
  Zu sehen sind zuerst nur die wichtigen Einstellungen. Alles Weitere wie bei der Cover Control Automation (und/oder-Bedingungen, Helligkeit, Wartezeiten, Erzwingen, Verhalten im Detail) erscheint mit **Experte**.
- **Kompass:** Beim Sonnenschutz tippst du an, wohin das Fenster zeigt. Der Bereich, in dem die Sonne zählt, und die Sonne jetzt sind eingezeichnet.
- **Tagesleiste:** Für jedes Verhalten und an jedem Rollladen zeigt eine Leiste, wann heute geöffnet wird, wann Beschattung möglich ist und wann geschlossen wird. Dazu steht „Als Nächstes: …“ am Rollladen.
- **Anwesenheit und Urlaub aus Hauswerk:** Je Verhalten wählbar, was passiert, wenn niemand zu Hause ist (wie immer, tagsüber zu, beschattet). Im Urlaub lassen sich die Zeiten zufällig verschieben. Eigene Sensoren dafür braucht Rollwerk nicht.
- **Böen-Sensor unter Hauswerk › Wetter:** gilt für alle Module. Ein in Rollwerk gewählter Sensor wird übernommen.

### Geändert
- Die Einstellungsliste von Rollwerk zeigt je Verhalten eine Zeile statt zwölf; Feiertage, Sonnenstand, Wetter und Sturmgrenze kommen nur noch aus Hauswerk.

### Behoben
- **Raumnamen abgeschnitten:** Auf den Raumkacheln (kompakt und detailliert) stehen lange Namen jetzt vollständig, bei Bedarf in zwei Zeilen; die Symbole stehen darunter.

## 0.26.0 – 2026-11-16

### Neu
- **Assistent „Raum anlegen“** in Heizwerk, in sechs Schritten:
  1. **Raum:** Bereich aus Home Assistant wählen; der Name wird übernommen. Bereiche, die schon angelegt sind, erscheinen ausgegraut.
  2. **Nutzung:** Wohnzimmer, Schlafzimmer, Kinderzimmer, Bad, Küche, Büro oder Flur. Daraus kommen Vorschläge für Komfort/Eco und Heizzeiten; am Raumnamen wird die Nutzung vorausgewählt.
  3. **Heizung:** Heizkörper, Fußbodenheizung oder beides (Mischbetrieb).
  4. **Geräte:** Thermostate, Fenster-/Türkontakte, Temperatur- und Feuchtesensor sowie der Schalter der Fußbodenheizung werden im Bereich gefunden und vorausgewählt; andere lassen sich hinzufügen. Im Mischbetrieb wird je Heizkörper „Zusatz“ oder „folgt Wand“ gewählt.
  5. **Zeiten:** Komfort und Eco; dazu ein gemeinsamer Heizplan oder eine Vorlage.
  6. **Fertig:** Zusammenfassung, wahlweise danach alle Einstellungen des Raums öffnen.
- „Ohne Assistent“ öffnet wie bisher den vollständigen Raum-Dialog.

## 0.25.1 – 2026-11-16

### Geändert
- **Geräte wählen:** Nach einem Tipp auf „Passt“ bzw. „Wählen“ schließt sich die Auswahl sofort – auch dort, wo mehrere Geräte möglich sind. Mit „Weitere hinzufügen“ öffnet sie sich wieder.

## 0.25.0 – 2026-11-16

### Neu
- **Rollwerk-Profile nach dem Vorbild der Cover Control Automation (CCA):** Einstellungen stehen jetzt in Profilen, die du Rollläden zuordnest. Abschnitte: Funktionen, Positionen, Zeiten (früh/spät, Werktag/frei, Arbeitstag morgen, Kalender), Helligkeit, Sonnenhöhe, Lüften, Beschattung (Bedingungen mit und/oder aus Richtung, Höhe, Helligkeit, Temperatur innen/außen, Vorhersage, Wetterlage, eigenem Schalter; Wartezeiten), Bewohner, Von Hand (Übersteuerung halten und zurücksetzen), Verzögerung, Erzwingen und Verhalten.
- **Je Rollladen zwei Kontakte:** „ganz offen“ (Aussperrschutz) und „gekippt“ (Lüftungsstellung).
- **„Automatik übernimmt“** auf der Rollläden-Seite beendet eine Übersteuerung von Hand.
- **Nach Neustart:** wahlweise verpasste Wechsel nachholen.

### Geändert
- Die bisherigen Einstellungen (Öffnen, Schließen, Sonnenschutz, Fassade, Tür) werden beim ersten Start in Profile übernommen – je Fassade eins mit passender Himmelsrichtung.
- Der Urlaubs-Zufall entfällt; dafür gibt es je Profil eine zufällige Verzögerung.

## 0.24.1 – 2026-11-16

### Neu
- **Eigene Symbole für Heizwerk und Rollwerk:** gleiche Hausform wie das Hauswerk-Logo – Heizwerk in Orange mit Heizkörper, Rollwerk in Blau mit Rollladen. Sie stehen in den Modul-Reitern, in der unteren Leiste am Handy und unter *Einstellungen › Module*. Das Hauswerk-Logo bleibt unverändert.

## 0.24.0 – 2026-11-16

### Neu
- **Modul Rollwerk:** Rollläden morgens auf (Sonnenaufgang mit „frühestens“ für Werktag und Wochenende, oder feste Uhrzeit), abends zu (Sonnenuntergang mit „spätestens“, oder feste Uhrzeit), **Sonnenschutz** nach Fassade, Sonnenstand und Außentemperatur, **Sturmschutz** (hoch ab der Sturmgrenze aus Hauswerk › Wetter) und **Aussperrschutz** (bei offener Tür nicht herunterfahren). Von Hand verstellte Rollläden bleiben bis zum nächsten Wechsel so. Eigene Seite mit allen Rollläden nach Räumen, ↑ ■ ↓, Schieberegler und „Alle hoch/runter“; Einstellungen je Rollladen (Fassade, Nachtstellung, Tür, Automatik). Im Urlaub auf Wunsch zufällige Zeiten.
- **Heizkörper bleibt kalt:** Steht ein Ventil eine Stunde lang auf 90 % oder mehr und der Raum wird nicht wärmer, erscheint ein Hinweis (Luft im Heizkörper, Ventilstift, Heizung?) und auf Wunsch eine Nachricht. Bei mehreren Räumen gleichzeitig: Hinweis, die Heizung zu prüfen.
- **Wärmeanforderung:** Heizwerk kann den Wärmeerzeuger (z. B. die Zone der Vaillant-Anlage) absenken oder ausschalten, wenn kein Raum Wärme braucht, und beim Vorheizen anheben. Sobald ein Raum Wärme braucht, kommt der alte Wert sofort zurück. Standardmäßig aus – unter *Heizwerk › Einstellungen › Wärmeanforderung* einschalten.
- **Ventilverlauf im Bericht:** Ø Ventilöffnung je Raum und Stunde als Wärmekarte – zeigt, welche Räume viel Wärme brauchen und ob Komfortzeiten zu früh oder zu spät beginnen.
- **Diagnose herunterladen:** unter *Geräte & Dienste › Hauswerk › ⋮* – Einstellungen, Zustände aller beteiligten Geräte und das Protokoll als Datei, zur Fehlersuche.

### Geändert
- Die Ventilöffnung liest jetzt auch Hauswerk selbst (nicht nur das Panel) – aus dem Thermostat, aus %-Sensoren am selben Gerät und aus den Anzeige-Geräten (Fußbodenheizung an = 100 %).

## 0.23.3 – 2026-11-16

### Neu
- **Thermostate anderer Hersteller erkennen:** Wandthermostat oder Heizkörper-Thermostat erkennt Hauswerk jetzt auch bei Bosch (Smart Home, Zigbee BTH-RA/BTH-RM, EasyControl), tado, Netatmo, Danfoss Ally, Aqara, AVM FRITZ!DECT, Honeywell evohome, Drayton Wiser, Eurotronic, Eve, Sonoff, Hive, Shelly, Viessmann, Homematic (klassisch) u. a. – am Modell aus dem Geräte-Register, sonst am Namen. Das gilt für die Überschriften, die Rollen und die Kopplung.
- **Ventilöffnung weiterer Hersteller:** auch Bosch „Ventilstößel“, tado „Heizleistung“ und Netatmo „heating_power_request“ werden als Ventilöffnung bzw. Heizleistung angezeigt.

## 0.23.2 – 2026-11-16

### Geändert
- **Geräte mit Art als Überschrift:** Gewählte Geräte, die Rollen der Thermostate und die Geräteliste der Raumseite zeigen jetzt oben die Art des Geräts (z. B. Wandthermostat, Heizkörper-Thermostat, Fußbodenheizung, Fensterkontakt, Temperatursensor, Ventilöffnung) und darunter den Namen der Entität mit Zustand. Die Art erkennt Hauswerk am Gerätemodell, an der Geräteklasse oder am Namen.

## 0.23.1 – 2026-11-16

### Geändert
- **Rolle der Thermostate:** Kopplung und Mischbetrieb unter *Raum › Geräte* sind zu einer übersichtlichen Liste zusammengefasst. Jedes Thermostat steht mit Art, Zustand und Ventilöffnung da; das Wandthermostat „stellt ein“, jeder Heizkörper bekommt per Tipp eine Rolle: **Folgt Wand** (Heizgruppe der CCU), **Selbst** (Hauswerk stellt ihn auf das Raum-Soll) oder **Zusatz** (Mischbetrieb). Die Erklärung steht aufklappbar unter „Was bedeuten die Rollen?“. Die Rolle „Selbst“ gibt es jetzt je Heizkörper statt nur für den ganzen Raum.

## 0.23.0 – 2026-11-16

### Neu
- **Mischbetrieb – Heizkörper als Zusatzheizung:** Für Räume mit Fußbodenheizung und Heizkörper. Unter *Raum › Geräte* einzelne Heizkörper-Thermostate als Zusatzheizung wählen. Die Fußbodenheizung über das Wandthermostat trägt die Grundlast; die gewählten Heizkörper bleiben zu (Frostschutz) und heizen nur mit, wenn der Raum zu weit unter Soll liegt (Standard 0,5 °C), beim Vorheizen und beim Boost – bis das Soll fast erreicht ist. Ihr Messfehler am Heizkörper wird mit der Temperatur des Wandthermostats ausgeglichen. Heizkörper, die nicht gewählt sind, bleiben in der Heizgruppe und folgen weiter dem Wandthermostat. An Kachel, Schnellmenü und Raumseite zeigt ein Heizkörper-Symbol, wenn er nachhilft; Wechsel stehen im Protokoll.

### Geändert
- **Raumtemperatur ohne Raumsensor:** Sind im Raum Wandthermostat und Heizkörper-Thermostate eingetragen, zählt nur noch der Messwert des Wandthermostats (Heizkörper-Thermostate messen am Heizkörper zu warm).

## 0.22.1 – 2026-11-16

### Behoben
- **Kacheln unten abgeschnitten (Handy):** Die untere Navigationsleiste verdeckte das Ende der letzten Kachel bzw. des letzten Widgets – auch ganz nach unten gescrollt. Die Seite lässt unten jetzt genug Platz.

## 0.22.0 – 2026-11-16

### Neu
- **Zweite Regelung erkennen:** Nennt eine andere Integration (z. B. ein anderes Heizungs- oder Raumklima-Programm, Better Thermostat) eines deiner Thermostate, oder stellen Automationen, Skripte oder Integrationen es wiederholt um (3-mal in 2 Stunden), erscheint unter der Glocke „Zweite Regelung stellt dasselbe Thermostat“ – mit Namen der Automation bzw. Integration. Solche Änderungen stehen im Protokoll als „von …“ statt „am Thermostat gedreht“.
- **Wandthermostat und Heizkörper gekoppelt:** Sind in einem Raum ein Wandthermostat und Heizkörper-Thermostate eingetragen (z. B. Homematic IP HmIP-WTH und HmIP-eTRV), stellt Hauswerk nur noch das Wandthermostat – es gibt den Wert in der CCU selbst an die Heizkörper weiter. Hauswerk prüft das laufend: weicht ein Heizkörper länger als 15 Minuten ab, stellt es ihn wieder selbst und meldet das. Abschaltbar je Raum unter *Geräte*.
- **Funk-Auslastung (Duty Cycle):** Hauswerk liest die Duty-Cycle-Sensoren der Homematic-CCU, des Access Points bzw. Routers. Ab 70 % (einstellbar) sendet es nur noch Wechsel der Betriebsart und Änderungen ab 1 °C, höchstens alle 15 Minuten je Thermostat, und lässt Ventil- und Kalibrier-Befehle weg. Meldet ein Gerät „Duty Cycle erreicht“, bekommt es solange keine Befehle. Neu unter *Hauswerk › Einstellungen › Funk-Auslastung* mit Befehlen pro Stunde.

## 0.21.1 – 2026-11-16

### Behoben
- **Ventilöffnung wurde nicht angezeigt** bei Thermostaten, die sie als eigenen Sensor melden (z. B. Homematic IP „Ventilöffnungsgrad“, Zigbee „pi_heating_demand“). Hauswerk sucht diesen %-Sensor jetzt automatisch am selben Gerät wie das Thermostat – an der Raumkachel, im Schnellmenü und auf der Raumseite.

## 0.21.0 – 2026-11-16

### Neu
- **Schnellmenü per Tipp auf die Raumkachel:** Ein Tipp auf eine Kachel (detailliert oder kompakt) öffnet ein Menü für manuelle Änderungen – Wunschtemperatur mit ± oder Komfort/Eco, Dauer (bis zum nächsten Planwechsel, 1, 2, 4 oder 8 Stunden), Boost, zurück zum Plan sowie Sprung zu Raumseite, Heizplan und Automatik. Oben stehen Betriebsart, Ist- und Sollwert, Luftfeuchte, Ventilöffnung und Fußbodenheizung auf einen Blick. Manuelle Änderungen dürfen alle Benutzer.

### Geändert
- Die Raumkacheln zeigen nicht mehr „Heizkörper“ oder „Flächenheizung“.
- Die **Fußbodenheizung** erscheint nur noch als Symbol, solange sie heizt; Name und Zustand stehen im Quickinfo. Die **Ventilöffnung** steht weiter mit % an der Kachel.

## 0.20.3 – 2026-11-16

### Behoben
- **Heizpläne am Handy:** Beim Einstellen einer Uhrzeit sprang die Seite heraus und der Uhrzeit-Wähler schloss sich. Jetzt bleibt er offen; Vorschau, Dauer und Speicherleiste passen sich trotzdem sofort an.
- **Speichern verdeckt:** Die Speicherleiste von Heizplänen und Einstellungen liegt am Handy jetzt über der unteren Navigationsleiste. Dialoge nutzen die tatsächlich sichtbare Bildschirmhöhe, damit „Speichern“ in der App nicht unter den Leisten verschwindet.

## 0.20.2 – 2026-11-16

### Neu
- **Fußbodenheizung als Schalter:** Unter *Raum › Geräte › Weitere Geräte – nur anzeigen* lassen sich jetzt auch Schalter wählen (`switch.*`, `input_boolean.*`), z. B. der Heizkreis oder Stellantrieb einer Fußbodenheizung.
- **Symbole für Ventil und Fußbodenheizung** an der Raumkarte und der kompakten Kachel: Ventil mit Öffnung in %, Fußbodenheizung mit an/aus (orange, solange sie heizt). Auf der Raumseite stehen beide mit ihren Werten in der Geräteliste.

## 0.20.1 – 2026-11-15

### Geändert
- **Feiertage** stehen jetzt unter *Hauswerk › Einstellungen › Anwesenheit* statt bei Heizwerk – sie gelten künftig für alle Module. Ein schon gewählter Arbeitstag-Sensor wird beim Start automatisch übernommen.

## 0.20.0 – 2026-11-15

### Neu
- **Personen hinzufügen:** Unter *Anwesenheit › Wer wohnt hier?* weitere Personen oder Handys/Tracker wählen – oder eine neue Person direkt in Home Assistant anlegen (nur Administratoren).
- **Sonnenstand wählbar:** Unter *Wetter* die Entität der Integration „Sonne“ festlegen (Standard `sun.sun`).
- **Benachrichtigungsart je Anlass:** Aus, Protokoll, Normal oder Wichtig. „Wichtig“ kommt sofort, auch in der Ruhezeit, durchbricht „Nicht stören“ auf dem iPhone und hat hohe Priorität auf Android.
- **Mitteilung in Home Assistant:** Nachrichten auf Wunsch zusätzlich in der Seitenleiste von Home Assistant; sie verschwinden von selbst, sobald der Anlass erledigt ist.
- **Geräte nur anzeigen:** Am Raum unter *Geräte* weitere Geräte eintragen, z. B. Heizkörper-Thermostat oder Stellantrieb der Fußbodenheizung neben dem Wandthermostat. Heizwerk zeigt deren Ventilöffnung an Raumkarte und Raumseite, stellt aber nur die Thermostate ein.

### Behoben
- Im Shortcut-Widget (und anderen kleinen/mittleren Widgets) verschwand die letzte Reihe im Ausblend-Verlauf am unteren Rand.

## 0.19.0 – 2026-11-15

### Neu
- **Benachrichtigungen aufs Handy** über die Home-Assistant-App: Fenster lange offen, Thermostat nicht erreichbar, Frost erwartet und Batterie schwach – mit Ruhezeit und Testnachricht. Jede Nachricht steht auch im Protokoll unter „Nachrichten“.
- **Batterie-Warnung:** Batterie-Sensoren an Thermostaten, Fensterkontakten und Raumsensoren werden automatisch gefunden; unter 20 % erscheint ein Hinweis unter der Glocke.
- **Vorheizen nach Wetter:** bei Kälte früher, an milden Tagen später. Lernendes Vorheizen rechnet auf 5 °C außen um.
- **Lüften & Schimmelschutz:** Hinweis „Jetzt lüften“ nach absoluter Feuchte und Taupunkt; nach dem Duschen kurz nachheizen.
- **Fenster ohne Kontakt erkennen:** fällt die Raumtemperatur in 5 Minuten stark, startet die Fensterpause.
- **Feiertage wie Wochenende** über den Sensor der Integration „Arbeitstag“.

## 0.18.2 – 2026-11-15

### Neu
- **Eigenes Logo** für Hauswerk unter *Geräte & Dienste* und in HACS (ab Home Assistant 2026.3) und oben links im Panel.

## 0.18.1 – 2026-11-15

### Geändert
- Die **Entitätssuche** klappt erst nach „Hinzufügen“ auf.
- **Wetter:** Wetterquelle und Außentemperatur über die Entitätssuche wählen.

### Behoben
- Der Dialog **Darstellung** war seit 0.16.0 leer.

## 0.18.0 – 2026-11-15

### Geändert
- **Hauswerk-Kern:** Anwesenheit, Urlaub, Wetter, Darstellung, Widgets und Berechtigungen gehören jetzt zu Hauswerk selbst und gelten für alle Module (eigener Speicher `hauswerk.haus`). Bestehende Einstellungen werden beim ersten Start automatisch übernommen.
- Die Schalter Urlaub und Gäste gehören zum Kern; ihre Entitäts-IDs bleiben gleich.

### Intern
- Automatische Prüfung bei jedem Push (Tests, hassfest, HACS) und eine Panel-Vorschau ohne Home Assistant.

## 0.17.0 – 2026-11-15

### Neu
- **Entitätssuche** mit Vorschlägen, Trefferquote, Gruppierung nach Raum und Filtern.
- **Anwesenheit** neu gestaltet: Personen per Tipp, Abstand nach Hause in Metern, Wohnungs-Zone.

### Geändert
- Temperaturunterschiede überall in °C statt K.

## 0.16.0 – 2026-11-15

### Neu
- **Wetter-Einstellungen** mit aktuellen Werten, Sonnenauf- und -untergang sowie Grenzwerten für Kälteeinbruch und Sturm.
- **Protokoll:** was wann warum entschieden wurde – 14 Tage, live, mit Filtern und Suche.

## 0.15.0 – 2026-11-15

### Neu
- **Darstellung:** Design, Akzentfarbe, Hintergrund nach Tageszeit, Wetter und Uhr in der Kopfzeile, Größe je Gerät.

## 0.14.0 – 2026-11-15

### Neu
- **Menüführung:** Start ist das Hauswerk-Dashboard mit Widgets aller Module, Heizwerk ist ein eigenes Modul, zentrale Einstellungen hinter dem Zahnrad.
- Versionen erscheinen in HACS jetzt als richtige Releases.
