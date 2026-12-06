# GESTRANDET – Briefing für ChatGPT

Hallo! Ich entwickle zusammen mit Claude (Claude Code, eine KI, die den Code schreibt) ein Browserspiel. Du bekommst hier das komplette Konzept, den aktuellen Stand und meine Wünsche. Bitte lies alles durch, dann habe ich zwei Aufgaben für dich (ganz unten).

Spiel-Link zum Anschauen: [HIER DEINEN VERCEL-LINK EINFÜGEN]
Code (öffentlich): https://github.com/JojoBongo07/Remote-Controll (Datei `gestrandet.html`)

---

## 1. Idee in einem Satz

Ein 3D-Incremental-Spiel im Browser, in dem man wirklich herumläuft: Ein Astronaut ist auf einem fremden Planeten abgestürzt, baut Rohstoffe von Hand ab, automatisiert mit Maschinen immer mehr und repariert Teil für Teil seine Rakete, um zu entkommen.

Kein Cookie-Clicker mit Upgrade-Liste. Der Fortschritt soll sich wie ein Incremental anfühlen (Zahlen wachsen, Automatisierung, alles wird größer und schneller), wird aber aktiv in der 3D-Welt erspielt. Vorbilder für das Gefühl: neue Incrementals wie „Build the Pyramids“ oder „Needle in a High Stack“.

## 2. Rahmen

- Plattform: PC-Browser, eine einzige HTML-Datei, Three.js (3D), Low-Poly-Stil.
- Steuerung: WASD laufen, Maus schauen (Mauszeiger wird eingefangen), Leertaste springen (gedrückt halten = Jetpack), Shift sprinten, E interagieren, linke Maustaste halten = abbauen, rechte Maustaste = Timing-Treffer, F = Schockpuls, M = Karte, Esc = Pause.
- Ein Durchlauf bis zum Raketenstart: ca. 1–2 Stunden (ich habe 1 h 20 min gebraucht).
- Speichert automatisch im Browser. Alle Texte auf Deutsch.

## 3. Spielablauf (Kern-Loop)

1. Rohstoffe von Hand abbauen (Maustaste halten). Dabei erscheint regelmäßig ein schrumpfender Ring: Wer im richtigen Moment rechts klickt, bekommt einen „PERFEKT!“-Treffer mit doppeltem Ertrag und Combo.
2. Der Rucksack ist begrenzt (Start: 20 Plätze). Man läuft zurück zur Basis und lagert alles im Lager ein.
3. Auf Bauplätzen an der Basis baut man Maschinen, die automatisch weiterproduzieren, auch während man unterwegs ist (und offline, max. 1 Stunde).
4. Upgrades kauft man an Stationen, zu denen man hinläuft (kein Menü-Shop).
5. Gesperrte Gebiete öffnen sich mit dem passenden Schutz-Upgrade (Metroidvania-artig). Jedes Gebiet hat neue, wertvollere Rohstoffe.
6. Raketenteile sind die großen Meilensteine. Finale: Countdown und Raketenstart.

## 4. Welt und Gebiete

| Gebiet | Richtung | Gefahr | Benötigtes Upgrade | Neuer Rohstoff |
|---|---|---|---|---|
| Absturzkrater (Start, Basis) | Mitte | keine | – | Stein, Eisenerz, Faserpflanze |
| Frosttundra | Norden | Kälte | Thermoanzug | Eiskristall |
| Glutschlucht | Osten | Hitze | Kühlsystem | Glutgestein |
| Sporensumpf | Süden | Giftgas | Atemfilter | Sporenkapsel |
| Schattenhöhlen | Westen, auf einem Plateau | Dunkelheit | Scheinwerfer + Jetpack (um hinaufzukommen) | Leerenkristall |

Ohne Schutz füllt sich eine Gefahrenanzeige. Wenn sie voll ist, wird man ohnmächtig, verliert die Hälfte des Rucksacks und wacht an der Basis auf.

Weitere Rohstoffe: Stahlplatten (aus Eisenerz, Raffinerie), Legierung (Raffinerie, später), Sternmetall (nur von Meteoriten).

## 5. Maschinen (auf Bauplätzen, mit Stufen und steigenden Kosten)

- Bohrer: Stein + Eisenerz
- Pflanzenfarm: Faserpflanze
- Raffinerie: Eisenerz → Stahlplatten, später Legierung
- Sammeldrohnen-Hangar: Drohnen fliegen in freigeschaltete Gebiete und sammeln deren Rohstoffe
- Solarfeld und Fusionsreaktor: Energie (zu wenig Energie = Maschinen laufen langsamer)

## 6. Stationen und Upgrades

- Werkbank: Rucksack, Abbautempo, Sprint-Ausdauer, Lauftempo, Jetpack, Jetpack-Tank, Begleitdrohne (fliegt mit und baut mit ab), Schockpuls, Magnet
- Anzug-Labor: Thermoanzug, Kühlsystem, Atemfilter, Scheinwerfer, Anzug-Panzerung
- Signalturm: reparierbar, deckt Rohstoffadern auf der Karte auf
- Raketenrampe: die 5 Raketenteile, dann die Startsequenz

## 7. Raketenteile (Meilensteine)

1. Rumpfplatten (Krater-Rohstoffe + Stahl), ca. Minute 12
2. Navigationscomputer (braucht Eiskristall), ca. Minute 27
3. Triebwerk (braucht Glutgestein, Legierung, etwas Sternmetall), ca. Minute 45
4. Lebenserhaltung (braucht Sporenkapseln), ca. Minute 57
5. Leerenkern-Antrieb (braucht Leerenkristall + viel Sternmetall), ca. Minute 78
6. Raketenstart, ca. Minute 84

## 8. Aktive Momente (damit es nicht nur Farmen ist)

- Meteoritenschauer alle 4–6 Minuten: Warnung, Einschläge mit Lichtstrahl, man muss hinrennen. Der Krater mit Sternmetall verschwindet nach 75 Sekunden.
- Tag/Nacht-Zyklus (6 Minuten): Nachts leuchten Kristalle und geben doppelten Ertrag.
- Krümler: kleine Kreaturen (violett, mit Steinpanzer und leuchtenden Antennen). Sie schleichen nachts zum Lager, klauen Rohstoffe und fliehen. Man verjagt sie durch Anrempeln oder mit dem Schockpuls.
- Timing-Treffer beim Abbauen (siehe oben).

## 9. Aktueller Stand

- Komplett durchspielbar bis zum Raketenstart. Ein automatischer Test (58 Prüfschritte) läuft ohne Fehler.
- Grafik: stilisiertes Low-Poly mit Licht, Schatten, Himmel mit Ringplanet, animierter Lava, Schnee, Sumpfwasser und leuchtenden Kristallen. Drei Grafikstufen.
- Neuer Astronaut und Krümler wurden in Blender modelliert, nach meinen Referenzbildern. Der Astronaut hat im Spiel noch einen Animationsfehler (Körperteile verdrehen sich).
- Sounds: echte, frei lizenzierte Aufnahmen (CC0) für Abbauen, Schritte, Umgebung und Musik, sonst im Code erzeugte Klänge.

## 10. Mein bisheriges Feedback nach 1 h 20 min Spielzeit

- Ich bin bis zum Raketenstart gekommen. Ich hatte immer etwas zu tun und habe alles verstanden.
- Am meisten Spaß: sich in neue Gebiete „reingrinden“.
- Gezogen hat sich: der Grind am Ende mit den Meteoriteneinschlägen (Sternmetall).
- Ausdauer: Wenn man mehr Ausdauer kauft (z. B. 13 Sekunden Sprint), lädt sie danach sehr langsam auf. Sie soll immer gleich schnell komplett aufladen.
- **Größter Kritikpunkt: die Oberfläche.** Menüs, Karte und die Ressourcen-Leiste links sehen nach „KI-Look“ aus, wie generisch programmiert. Es fehlt das einladende, gemütliche, liebevolle Incremental-Gefühl mit kleinen Details. Die Karte sieht schlecht aus.

---

## Aufgabe 1: Was ich beim nächsten Durchspielen gezielt testen soll

Claude kann vieles nicht selbst prüfen, weil es nur eine Testumgebung ohne echte Grafikkarte, ohne Lautsprecher und ohne echtes Spielgefühl hat. Erstell mir bitte eine übersichtliche Test-Checkliste, die ich beim Spielen abhaken kann. Sie soll besonders diese Punkte abdecken:

1. **Spielgefühl:** Macht das Abbauen Spaß? Fühlt sich der Timing-Treffer gut an? Ist das Hin- und Herlaufen zwischen Gebiet und Basis zu lang?
2. **Tempo pro Phase:** Wann ging es zu langsam oder zu schnell? Bitte mit Uhrzeit/Minute notieren, z. B. „Minute 30–40 zäh, weil …“.
3. **Incremental-Gefühl:** Merkt man, dass immer mehr von allein läuft? Sind die Zahlen befriedigend? Fehlt ein „Wow, jetzt geht's ab“-Moment?
4. **Oberfläche:** Was genau wirkt „KI-artig“? Am besten mit Screenshots: Ressourcen-Leiste, Stationsfenster, Karte, Pausemenü, Zielanzeige.
5. **Astronaut und Krümler:** Sehen die Animationen gut aus (Gehen, Rennen, Springen, Abbauen, Jetpack)? Sind die Krümler süß, nervig oder egal?
6. **Sounds:** Klingt irgendetwas künstlich, zu laut, zu leise oder nervig nach längerer Zeit? Passt die Musik?
7. **Leistung:** Läuft es flüssig? Ruckelt es irgendwo (welches Gebiet, Tag/Nacht, welche Grafikstufe)? Gibt es Grafikfehler wie schwarze Flächen oder flackernde Objekte?
8. **Klarheit:** Wusste man immer, was als Nächstes zu tun ist? War die Karte hilfreich?
9. **Gefahren und Meteoriten:** Waren die Gefahrenzonen fair? Waren Meteoriten spannend oder stressig?
10. **Bugs:** Alles, was sich komisch verhält, mit kurzer Beschreibung und am besten einem Screenshot.

Bitte als kurze Checkliste formatieren, die ich nebenbei ausfüllen kann. Dazu Ideen, was das Spiel noch charmanter und „incremental-süchtiger“ machen würde, passend zum Konzept oben.

## Aufgabe 2: Stilblatt für die Oberfläche (Bild)

Bitte erstelle dieses Bild:

> Stilblatt für die Spieloberfläche (UI) des gemütlichen 3D-Incremental-Spiels „GESTRANDET“: Ein Astronaut ist auf einem bunten Alien-Planeten abgestürzt, sammelt Rohstoffe, baut Maschinen und repariert seine Rakete. Gemütlicher, handgemachter, liebevoller Look mit vielen kleinen Details, KEIN generisches dunkles Sci-Fi-HUD. Farben passend zum Astronauten: warmes Beige, Orange, Anthrazit, Cyan-Akzente. Zeige auf einem Querformat-Blatt: (1) die Ressourcen-Leiste oben links mit kleinen gezeichneten Icons für Stein, Eisenerz, Faserpflanze, Stahlplatten, Eiskristall, Glutgestein, Sporenkapsel, Leerenkristall, Sternmetall, mit Zahlen wie „12,4K“ und „+3,2/s“, (2) eine Rucksack-Anzeige „Rucksack 14/20“, (3) ein Stations-Fenster „Werkbank“ mit 3 Upgrade-Karten (z. B. „Rucksack – Stufe 2“, Kosten mit Ressourcen-Icons, Button „Verbessern“), (4) eine Weltkarte im Stil einer handgezeichneten Expeditionskarte mit 5 Gebieten (Absturzkrater, Frosttundra, Glutschlucht, Sporensumpf, Schattenhöhlen), Symbolen für Basis und Stationen und Spieler-Pfeil, (5) Buttons, Ziel-Anzeige „Ziel: Baue einen Bohrer“, Ausdauer- und Jetpack-Balken, (6) Schriftbeispiel und Farbpalette. Alle Texte genau so auf Deutsch.

Gern 2–3 Varianten, damit ich aussuchen kann.
