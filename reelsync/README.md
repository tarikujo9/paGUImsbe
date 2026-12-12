# reelsync

Setzt den Ton aus Ableton automatisch unter ein Handyvideo: findet den Versatz über den Kameraton,
tauscht die Tonspur aus und schneidet das Video auf den Teil, in dem Musik läuft. Das Bild wird nicht neu
kodiert (Qualität und Hochformat bleiben wie aufgenommen).

## Einrichten (Mac, einmalig)

Im Ordner `reelsync`:

```
brew install ffmpeg
/usr/bin/python3 -m venv .venv
.venv/bin/pip install numpy
```

Apples eigenes Python (`/usr/bin/python3`) ist Absicht: Mit dem Homebrew-Python 3.15 ist `pip` hier abgestürzt.

## Benutzen

**Handy-Modus** – am Mac starten und laufen lassen: Doppelklick auf `reelsync.command` im Finder.
Beim ersten Mal fragt es nach dem Ordner mit den Exporten und merkt ihn sich in `ordner.txt`
(zum Ändern die Datei löschen). Von Hand geht es so:

```
.venv/bin/python reelsync.py serve ORDNER_MIT_ABLETON_AUDIO
```

Die Adresse bleibt immer gleich: am Handy einmal öffnen und als Lesezeichen oder auf dem
Home-Bildschirm ablegen.

Dann am Handy (gleiches WLAN, beliebiger Browser) die angezeigte Adresse öffnen, Video auswählen,
„Synchronisieren“ antippen, fertiges Video speichern.

Unter „Ton aus Ableton“ steht standardmäßig **Neueste Datei** (Unterordner eingeschlossen). Für eine
Aufnahme, die schon länger fertig ist, dort einfach den passenden Export aus der Liste wählen.

**Einmalig am Rechner:**

```
.venv/bin/python reelsync.py video.mov master.wav
```

## Automatischer Schnitt

Das Video beginnt 0,2 s bevor im Export die Musik einsetzt und endet 0,5 s nachdem sie ausgeklungen ist.
„Ausgeklungen“ heißt: 45 dB leiser als die lauteste Stelle. Die drei Werte stehen oben in `reelsync.py`
(`PRE`, `POST`, `QUIET_DB`). Liegt das Grundrauschen des Exports über der Schwelle, wird nichts abgeschnitten.

## Pegel

Der Ton wird immer mit 48 kHz geschrieben, egal mit welcher Rate exportiert wurde, und auf dem Mac mit Apples
AAC-Encoder (`aac_at`, derselbe wie in iMovie), sonst mit dem von ffmpeg. Ein sehr laut gemasterter Export kann beim Umrechnen in AAC Spitzen über der Vollaussteuerung bekommen. Die werden
hart abgeschnitten, wenn eine Plattform die Datei erneut umrechnet, und das kann knistern. Deshalb misst
reelsync die fertige Tonspur und dreht sie nur dann leiser, wenn ihre Spitze über −1 dBFS liegt (`PEAK_DB`
in `reelsync.py`); am Klang ändert sich sonst nichts. Im Terminal stehen die gemessene Spitze und die Absenkung.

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
- Die Schwellen `MIN_SCORE` und `QUIET_DB` sind bisher nur an künstlichem Material geprüft.
- Der bildgenaue Schnitt am Anfang setzt einen Player voraus, der Edit-Listen beachtet (Apple-Geräte tun das).

## Test

```
.venv/bin/python test_reelsync.py
```
