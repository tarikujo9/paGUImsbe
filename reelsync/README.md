# reelsync

Setzt den Ton aus Ableton automatisch unter ein Handyvideo: findet den Versatz über den Kameraton,
tauscht die Tonspur aus und lässt das Bild unangetastet (Qualität und Hochformat bleiben wie aufgenommen).

## Einrichten (Mac, einmalig)

```
brew install ffmpeg
pip3 install numpy
```

## Benutzen

**Handy-Modus** – am Mac starten und laufen lassen:

```
python3 reelsync.py serve ORDNER_MIT_ABLETON_AUDIO
```

Dann am Handy (gleiches WLAN) die angezeigte Adresse öffnen, Video auswählen, fertiges Video speichern.
Verwendet wird immer die **neueste** Audiodatei im Ordner (Unterordner eingeschlossen).

**Einmalig am Rechner:**

```
python3 reelsync.py video.mov master.wav
```

## Ton mit Mastering-Chain aus Ableton

Zwei Wege, beide liefern eine Datei in einem Ordner, den `serve` beobachten kann:

- **Export** wie bisher (Master rendern) in einen festen Ordner.
- **Resampling-Spur**: Audiospur mit „Audio From: Resampling“ scharf schalten und mit aufnehmen.
  Sie nimmt den Master-Ausgang auf, die Datei liegt nach dem Stoppen sofort in `<Projekt>/Samples/Recorded`.

## iPhone-Kurzbefehl (ungetestet)

Erspart die Webseite und schickt das Originalvideo statt einer von Safari umgerechneten Kopie:

1. „Fotos suchen“: Medientyp ist Video, sortiert nach Erstellungsdatum (neueste zuerst), Limit 1
2. „Inhalte von URL abrufen“: Adresse vom Mac, Methode POST, Haupttext: Datei (das Video aus Schritt 1)
3. „In Fotoalbum sichern“

## Grenzen

- Der Kameraton muss die Musik hörbar enthalten (Lautsprecher, nicht nur Kopfhörer).
- Kein Login: nur im eigenen WLAN laufen lassen.
- Die Schwelle `MIN_SCORE` ist bisher nur an künstlichem Material geprüft.

## Test

```
python3 test_reelsync.py
```
