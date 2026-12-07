# Granola-Bowl – Instagram-Reel (bearbeitbares Projekt)

**Ergebnis:** `output/granola_reel.mp4`: 1080×1920 (9:16), 30 fps, H.264 High, AAC 320 kbit/s, 22,23 s, −14 LUFS

## Schnittkonzept

- **Musik:** „I Kissed a Girl (Sped Up)“, 178 BPM. Das Reel nutzt den Refrain ab 24,587 s im Song: 16 Takte, die auf dem natürlichen Break des Songs enden.
- **Struktur:**
  1. **Hook (1 Takt):** Müsli rieselt in Echtzeit, eng geschnitten, Knusper-Sound über dem ersten „I kissed a girl“.
  2. **Vorbereitung (3 Takte):** schnelle Schnitte alle 2 Beats: Kühlschrank → Löffel → Waage → Schüssel → Becher öffnen.
  3. **Joghurt (4 Takte):** Jump-Cuts, bei denen die Schüssel sichtbar voller wird. Löffelkratzen als ASMR-Moment. Speed-Ramp in den Behälterwechsel.
  4. **Müsli (4 Takte):** Tüte greifen, Einfüllen in Echtzeit mit langsamem Push-in, danach eine Nahaufnahme mit Speed-Ramp 1× → 3× → 1×.
  5. **Abschluss (4 Takte + Break):** andrücken → Deckel → Klick → hochheben → Ergebnis → ab in den Kühlschrank.
- **Schnitt:** Jeder Schnitt sitzt framegenau auf dem Beat. Es gibt keine Übergangseffekte, nur harte Schnitte, dezente Zoom-Kicks auf Taktanfängen und weiche Push-ins.
- **Farbe:** Das HDR-Original (HLG) wird per Tonemapping zu SDR. Der Gelbstich der Küchenbeleuchtung wird zurückgenommen, dazu kommen eine sanfte S-Kurve und warme Lichter. Der Joghurt bleibt weiß, die Hauttöne bleiben natürlich.
- **Ton:** Die Musik läuft durchgehend. Vom Originalton bleiben nur 10 kurze Akzent-Sounds (0,3–0,7 s), so wie bei typischen POV-Reels.
  - Die Sounds: Knuspern am Hook, Besteck klirrt, Waage wird abgestellt, Schüssel auf der Waage, Löffel kratzt, Löffel klopft, Müsli rieselt, Deckel klickt, Behälter, Kühlschrank.
  - Die Shots sind so gelegt, dass die meisten Geräusche genau auf einem Beat landen.
  - Bei jedem Hit wird die Musik kurz um 5 dB abgesenkt, damit er durchkommt.
  - Umschalten in `project.json` unter `asmr`: `"mode": "hits"` (aktuell), `"mode": "full"` (Originalton durchgehend) oder `"enabled": false` (komplett stumm).
- **Weggelassen:** wacklige Laufwege, Wartezeiten beim Löffeln, die Familienfotos an der Kühlschranktür.
- **60 fps:** Das Rohmaterial hat echte 30 fps. Der Container meldet zwar 120, das sind aber nur Zeitstempel. 60 fps hätte doppelte oder künstlich interpolierte Frames bedeutet, deshalb wird in nativen 30 fps exportiert.

## Shot-Liste (aus project.json)

| # | Start im Reel | Beats | Shot | Quelle | Tempo | Sound-Hit (Quellzeit) |
|---|---|---|---|---|---|---|
| 1 |  0.00 s | 4 | `hook_pour` | 81.30 s | 1.0× | 81.36 |
| 2 |  1.35 s | 2 | `fridge_grab` | 1.05 s | 1.4× | – |
| 3 |  2.02 s | 2 | `spoon_drawer` | 6.23 s | 1.5× | 6.74 |
| 4 |  2.69 s | 2 | `scale_drawer` | 10.60 s | 1.6× | – |
| 5 |  3.37 s | 2 | `scale_table` | 13.45 s | 1.0× | 13.79 |
| 6 |  4.04 s | 2 | `bowl_on_scale` | 16.40 s | 1.6× | 16.71 |
| 7 |  4.72 s | 2 | `peel_lid` | 19.50 s | 1.5× | – |
| 8 |  5.39 s | 4 | `yogurt_reveal` | 21.00 s | 1.0× → 1.6× | – |
| 9 |  6.74 s | 2 | `dollop_1` | 26.60 s | 1.2× | – |
| 10 |  7.41 s | 2 | `dollop_2` | 41.00 s | 1.2× | – |
| 11 |  8.08 s | 4 | `scrape_asmr` | 56.64 s | 1.0× | 56.98 |
| 12 |  9.43 s | 2 | `dollop_3` | 61.10 s | 1.2× | 61.50 |
| 13 | 10.10 s | 2 | `dollop_ramp` | 64.50 s | 1.5× → 4× | – |
| 14 | 10.78 s | 4 | `swap_bowls` | 70.00 s | 2× → 4× → 2× | – |
| 15 | 12.13 s | 4 | `grab_muesli` | 77.20 s | 1.0× | – |
| 16 | 13.47 s | 8 | `pour_wide` | 78.52 s | 1.0× | 79.86 |
| 17 | 16.17 s | 4 | `pour_close` | 82.00 s | 1× → 3× → 1× | – |
| 18 | 17.51 s | 2 | `press_granola` | 95.00 s | 1.5× | – |
| 19 | 18.19 s | 2 | `lid_on` | 98.60 s | 1.8× | – |
| 20 | 18.86 s | 2 | `lid_press` | 101.20 s | 1.5× | – |
| 21 | 19.54 s | 2 | `yogurt_lid` | 104.03 s | 1.3× | 104.47 |
| 22 | 20.21 s | 2 | `lift` | 106.00 s | 1.6× | – |
| 23 | 20.88 s | 2 | `result` | 109.30 s | 1.0× | 109.89 |
| 24 | 21.56 s | 2 | `fridge_in` | 111.70 s | 1.3× | 112.31 |

## Änderungen vornehmen

Den gesamten Schnitt steuert `project.json`. Typische Änderungen:

| Wunsch | Feld |
|---|---|
| Einen anderen Moment zeigen | `src` (Sekunde im Rohvideo) |
| Shot länger oder kürzer | `beats` (1 Beat = 0,337 s, 4 Beats = 1 Takt). Die Summe muss 66 bleiben, damit das Reel auf dem Break endet |
| Schneller oder langsamer | `speed`: Zahl oder Kurve, z. B. `[[0, 1], [0.5, 3], [1, 1]]` |
| Enger oder weiter | `zoom`: Zahl oder `[Start, Ende]` |
| Bildausschnitt verschieben | `center`: `[x, y]` von 0 bis 1 |
| Sound-Akzent hinzufügen, entfernen oder lauter machen | `hits` im Shot: `[Quellzeit, Länge in s, Pegel in dB]` |
| Originalton durchgehend statt nur Akzente | `asmr.mode` = `"full"`, dann pro Shot `asmr_db` und `duck_db` |
| Anderer Song-Abschnitt | `music.start` |
| Farblook | `grade.ffmpeg_filter` |
| Shot entfernen oder hinzufügen | Eintrag in `shots` löschen oder kopieren |

Neu rendern:

```bash
pip install -r requirements.txt      # einmalig (dazu FFmpeg ≥ 6)
./prepare.sh                         # einmalig: SDR-Arbeitskopie aus dem Original
python render.py --preview           # schnelle Vorschau in 540×960, etwa 25 s
python render.py --stems             # Final in 1080×1920, zusätzlich Musik und ASMR als einzelne WAVs
```

## Ordner

- `media/source/`: Originaldateien, schreibgeschützt und unverändert (Video und Song)
- `media/work/`: SDR-Arbeitskopie und Stereo-Ton, wird von `prepare.sh` erzeugt
- `output/`: fertiges Reel, Vorschau und Tonspuren (`stems/`)
- `analysis/`: Beat-Raster, Bewegungsanalyse und Kontaktbögen des Rohmaterials
