# verboteneWörter

Partyspiel für ein Handy, das reihum geht: Eine Person erklärt ihrem Team einen Begriff und darf dabei die verbotenen Wörter auf der Karte nicht sagen. Verstöße melden die Mitspielenden: mit dem Knopf "Verboten!" auf dem Handy oder mit dem Buzzer auf einem zweiten Gerät.

1.391 Karten in acht Themen, jede mit Angabe, welche Altersgruppen den Begriff kennen. 2 bis 4 Teams, Timer, Punktestand, Rundenübersicht.

## Aufbau

| Pfad | Inhalt |
| --- | --- |
| `src/game.html` | Quelle des Spiels. Der Kartenblock darin ist erzeugt. |
| `cards/` | Die Karten, eine Datei pro Thema. Hier werden Karten ergänzt und geändert. |
| `web/index.html` | Erzeugt. Eigenständige Seite für einen beliebigen HTTPS-Server. |
| `ios/` | Xcode-Projekt der iOS-App. `ios/VerboteneWoerter/Web/game.html` ist erzeugt. |
| `tools/` | Kartenprüfung, Build-Skript, Tests, Erzeugung von Tönen und Icon. |

Die Überschriften-Schrift Barlow Condensed liegt für die App in `ios/VerboteneWoerter/Web/fonts/` (SIL Open Font License, siehe `OFL.txt` dort). Die Web-Seite lädt sie von Google Fonts.

## Karten, Altersgruppen und Themen

Vor dem Spiel wird gewählt, wer mitspielt: Kinder (8 bis 11), Jugendliche (12 bis 15), junge Erwachsene (16 bis 25), Erwachsene (ab 26). Es kommen nur Karten, deren Begriff **alle** gewählten Gruppen kennen. Spielen Kinder mit, fallen zum Beispiel "Algorithmus" und "Mietvertrag" weg; "Telefonzelle" kommt nur, wenn ausschließlich Erwachsene spielen. Voreingestellt sind Jugendliche, junge Erwachsene und Erwachsene. Die Themen zeigen, wie viele Karten für die Auswahl übrig bleiben.

Themen: Alltag & Wissen, Internet & Gaming, Film, Serien & Musik, Schule, Sport & Freizeit, Natur & Tiere, Essen & Trinken, Orte & Reisen, Berufe & Menschen.

Karten wiederholen sich so spät wie möglich. Das Gerät merkt sich die Reihenfolge der gespielten Karten, auch über mehrere Abende: Zuerst kommen Karten, die noch nie dran waren, danach die, die am längsten nicht gespielt wurden. Das Gedächtnis liegt auf dem Spielgerät. Ein anderes Handy oder eine neu installierte App fängt von vorn an.

## Spielernamen

In den Einstellungen lassen sich pro Team Namen eintragen (freiwillig, bis zu zwölf). Mit Namen zeigt die App, wer erklärt: Die Namen eines Teams wechseln sich in der Reihenfolge der Eingabe ab. Die Rückfrage nach einem Buzzer nennt die Person beim Namen ("Verstoß von Lena"). Das Tischgerät zeigt, wer erklärt und wer danach dran ist. Zwischen den Runden steht dort groß, wer als Nächstes erklärt, darunter die Teams mit ihren Namen. Eine Wertung je Person gibt es nicht.

Die Namen bleiben auf dem Gerät gespeichert und gehen sonst nur über die verschlüsselte Verbindung an das Tischgerät.

## iOS-App

Am Mac `ios/VerboteneWoerter.xcodeproj` in Xcode öffnen, unter "Signing & Capabilities" das Team wählen, iPhone anschließen und starten. Die App braucht weder Mikrofon noch Internet. Nur für ein Tischgerät fragt sie nach dem Zugriff auf das lokale Netzwerk.

Die App zeigt das Spiel in einer Web-Ansicht. Töne und Vibration sind nativ (`SoundBox.swift`), verbunden über `GameView.swift`. Die Töne sind auch bei stummgeschaltetem iPhone zu hören. Die Verbindung zu einem zweiten Gerät liegt in `PeerLink.swift`.

## Spielende

Am Ende feiert die App das Siegerteam absichtlich maßlos: Konfetti, Strahlenkranz, Fanfare und für jede Person im Team ein Ehrentitel. Das Tischgerät feiert mit. Bei Gleichstand gibt es Konfetti ohne Sieger. Wer in den Systemeinstellungen "Bewegung reduzieren" eingeschaltet hat, sieht das Ergebnis ohne Animation.

## Wertung korrigieren

Am Ende jeder Runde zeigt das Spielgerät alle Karten der Runde. Ein Tipp auf eine Karte ändert ihre Wertung: richtig geraten, Verstoß oder übersprungen. Der Punktestand passt sich sofort an, auch auf dem Tischgerät.

## Tischgerät

Ein zweites iPhone oder iPad liegt auf dem Tisch und dient als Buzzer. Es zeigt Zeit und Punktestand, das Gegnerteam meldet dort Verstöße. Drückt jemand den Buzzer, bleibt die Zeit stehen und der Tisch entscheidet gemeinsam, was war: ein Verstoß (ein Punkt Abzug), richtig geraten (ein Punkt) oder nichts (weiterspielen). Solange das Spiel angehalten ist, steht die Restzeit auf beiden Geräten über der Frage.

Das Tischgerät hat außerdem einen Pause-Knopf. Das Pause-Menü erscheint auf beiden Geräten, und beide können weiterspielen. Runde oder Spiel beenden kann nur das Spielgerät. Während einer Runde zeigt es dauerhaft die Karte mit Begriff und verbotenen Wörtern, darunter den Buzzer. Das ratende Team darf das Tischgerät deshalb nicht einsehen. Liegt es für alle sichtbar, blendet "Karte verbergen" die Karte aus.

Einrichten: Auf dem Spielgerät in den Einstellungen "Zweites Gerät als Buzzer verwenden" einschalten. Auf dem zweiten Gerät die App öffnen und "Dieses Gerät als Tischgerät verwenden" antippen.

Die Geräte verbinden sich direkt über MultipeerConnectivity (WLAN oder Bluetooth), verschlüsselt, ohne Internet und ohne Server. Jedes Gerät in der Nähe, das die App als Tischgerät startet, kann beitreten.

## Entwickeln

Alle Befehle im Mac-Terminal im Repo-Ordner:

```sh
python3 tools/cards.py        # Karten aus cards/ prüfen und in src/game.html schreiben
python3 tools/build.py        # web/index.html und die App-Kopie neu erzeugen
python3 tools/test_table.py   # Spielgerät und Tischgerät gegeneinander simulieren (braucht Playwright)
python3 tools/make_assets.py  # Töne und App-Icon neu erzeugen (braucht Pillow)
```

### Karten ergänzen

Karten stehen in `cards/`, eine Datei pro Thema (`a` Alltag, `i` Internet, `f` Film und Musik, `s` Schule und Sport, `n` Natur, `e` Essen, `o` Orte, `b` Berufe und Menschen), eine Zeile pro Karte:

```
Begriff|Wort1,Wort2,Wort3,Wort4,Wort5|Altersgruppen
```

Die wichtigsten verbotenen Wörter zuerst, weil bei der Einstellung "3 Wörter" nur die ersten drei gelten. Die Altersgruppen sind Buchstaben: `k` Kinder, `j` Jugendliche, `y` junge Erwachsene, `e` Erwachsene. Ohne Angabe passt die Karte für alle. `jye` heißt: ab Jugendlichen, `e`: nur Erwachsene, `kjy`: kennen eher die Jüngeren.

Danach `python3 tools/cards.py` und `python3 tools/build.py`. `cards.py` lehnt doppelte Begriffe, Karten ohne fünf Wörter und Allerweltswörter wie "nicht" oder "oben" als verbotenes Wort ab.

Die Karten vermeiden Fremdbezeichnungen für Völker, abwertende Wörter für Menschen und Berufsbezeichnungen, die nur ein Geschlecht meinen, wo es ein gebräuchliches neutrales Wort gibt.

Die Altersangaben sind eine Einschätzung, keine erhobenen Daten. Wenn eine Runde einen Begriff nicht kennt, die Angabe in der Kartendatei anpassen.
