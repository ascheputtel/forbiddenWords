# verboteneWörter

Partyspiel für ein Handy, das reihum geht: Eine Person erklärt ihrem Team einen Begriff und darf dabei die verbotenen Wörter auf der Karte nicht sagen. Das Mikrofon hört mit und meldet Verstöße.

196 Karten in vier Themen, zugeschnitten auf 14- bis 16-Jährige. 2 bis 4 Teams, Timer, Punktestand, Rundenübersicht.

## Aufbau

| Pfad | Inhalt |
| --- | --- |
| `src/game.html` | Quelle des Spiels: Karten, Worterkennung, Oberfläche. Nur diese Datei bearbeiten. |
| `web/index.html` | Erzeugt. Eigenständige Seite für einen beliebigen HTTPS-Server. |
| `ios/` | Xcode-Projekt der iOS-App. `ios/VerboteneWoerter/Web/game.html` ist erzeugt. |
| `tools/` | Build-Skript, Tests, Erzeugung von Tönen und Icon. |

## iOS-App

Am Mac `ios/VerboteneWoerter.xcodeproj` in Xcode öffnen, unter "Signing & Capabilities" das Team wählen, iPhone anschließen und starten. Beim ersten Mal in der App "Mikrofon testen" antippen und beide Erlaubnis-Fragen bestätigen.

Die App zeigt das Spiel in einer Web-Ansicht. Spracherkennung, Töne und Vibration sind nativ (`SpeechListener.swift`), verbunden über `GameView.swift`.

## Worterkennung

1. **Sprache zu Text.** In der App über Apples Speech-Framework. Kann das iPhone Deutsch lokal, wird die Erkennung auf dem Gerät erzwungen und kein Ton verlässt das Handy. Sonst läuft sie über Apple-Server; der Mikrofon-Test zeigt an, welcher Fall gilt. Im Browser übernimmt die Spracherkennung des Browsers.
2. **Text zu Treffer.** Läuft immer lokal in `src/game.html` (`GameLogic`). Deutsche Endungen werden abgeschnitten, damit "Geschenk" auch "Geschenke" trifft. Alltagswörter wie "zum Beispiel" lösen bei "Spiel" keinen Alarm aus.

Pro Karte startet die App die Erkennung neu und gibt ihr die Wörter der Karte als Hinweis mit. Wer gesprochen hat, kann das Mikrofon nicht unterscheiden. Deshalb fragt das Spiel bei jedem Treffer nach.

## Entwickeln

Alle Befehle im Mac-Terminal im Repo-Ordner:

```sh
python3 tools/build.py        # web/index.html und die App-Kopie neu erzeugen
node tools/test_logic.js      # Worterkennung gegen Beispielsätze prüfen
python3 tools/test_bridge.py  # Zusammenspiel Spiel/App simulieren (braucht Playwright)
python3 tools/make_assets.py  # Töne und App-Icon neu erzeugen (braucht Pillow)
```

Karten stehen in `src/game.html` im Block `RAW`, eine Zeile pro Karte: `Begriff|Wort1,Wort2,Wort3,Wort4,Wort5`. Die wichtigsten verbotenen Wörter zuerst, weil bei der Einstellung "3 Wörter" nur die ersten drei gelten.
