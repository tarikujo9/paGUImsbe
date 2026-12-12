# reelsync

Setzt den Ton aus Ableton automatisch unter ein Handyvideo: findet den Versatz über den Kameraton,
tauscht die Tonspur aus und lässt das Bild unangetastet (Qualität und Hochformat bleiben wie aufgenommen).

## Einrichten (Mac, einmalig)

Im Ordner `reelsync`:

```
brew install ffmpeg
/usr/bin/python3 -m venv .venv
.venv/bin/pip install numpy
```

Apples eigenes Python (`/usr/bin/python3`) ist Absicht: Mit dem Homebrew-Python 3.15 ist `pip` hier abgestürzt.

## Benutzen

**Handy-Modus** – am Mac starten und laufen lassen:

```
.venv/bin/python reelsync.py serve ORDNER_MIT_ABLETON_AUDIO
```

Dann am Handy (gleiches WLAN, beliebiger Browser) die angezeigte Adresse öffnen, Video auswählen,
„Synchronisieren“ antippen, fertiges Video speichern.

Unter „Ton aus Ableton“ steht standardmäßig **Neueste Datei** (Unterordner eingeschlossen). Für eine
Aufnahme, die schon länger fertig ist, dort einfach den passenden Export aus der Liste wählen.

**Einmalig am Rechner:**

```
.venv/bin/python reelsync.py video.mov master.wav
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
.venv/bin/python test_reelsync.py
```
