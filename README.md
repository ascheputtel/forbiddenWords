# NoGo: verbotene Wörter

Partyspiel für ein Handy, das reihum geht: Eine Person erklärt ihrem Team einen Begriff und darf dabei die verbotenen Wörter auf der Karte nicht sagen. Verstöße melden die Mitspielenden: mit dem Knopf "Verboten!" auf dem Handy oder mit dem Buzzer auf einem zweiten Gerät.

Fünf Sprachen (Deutsch, Englisch, Französisch, Spanisch, Italienisch), acht Themen, vier Altersgruppen. 2 bis 4 Teams, Timer, Punktestand, Rundenübersicht.

Der Name folgt in allen Sprachen dem Schema "NoGo: verbotene Wörter" (Hauptwort groß, Adjektiv klein). "NoGo" steht an drei Stellen: `BRAND` und `<title>` in `src/game.html` sowie `INFOPLIST_KEY_CFBundleDisplayName` in der Xcode-Projektdatei. Ob der Name frei ist, hat niemand geprüft.

## Aufbau

| Pfad | Inhalt |
| --- | --- |
| `src/game.html` | Quelle des Spiels: Aussehen, Texte aller Sprachen, Ablauf. Der Kartenblock darin ist erzeugt. |
| `cards/<Sprache>/` | Die Karten, je Sprache ein Ordner, je Thema eine Datei. |
| `web/index.html` | Erzeugt. Eigenständige Seite für einen beliebigen HTTPS-Server. |
| `ios/` | Xcode-Projekt der iOS-App. `ios/VerboteneWoerter/Web/game.html` ist erzeugt. |
| `store/listing.md` | Texte und Angaben für die Einreichung im App Store. |
| `tools/` | Kartenprüfung, Build-Skript, Test und Erzeugung der Töne. |

Die Schrift Fredoka liegt für die App in `ios/VerboteneWoerter/Web/fonts/` (SIL Open Font License, Lizenztext dort). Die Web-Seite lädt sie von Google Fonts.

## Aussehen und Startseite

Ein warmer Abend: nachtviolett als Grund, ein Verlauf von Gelb über Orange nach Pink für Marke, Begriff und alles, was etwas startet, dazu die runde Schrift Fredoka und große runde Formen. Jedes Team hat eine eigene Farbe. Die Entwürfe dazu liegen auf der Design-Leinwand "NoGo: drei Entwürfe" (Variante "A Sonnenuntergang").

Die Startseite ist ein Spielbrett, kein Formular: vorn stehen die Teams und der Startknopf. Die Einstellungen stecken hinter vier Feldern (Zeit, Teams & Runden, Wer spielt mit?, Themen) und dem Link "Sprache, Tischgerät und mehr".

Eine Runde darf drei Karten überspringen ("Weiter"). Das kostet nichts, danach ist der Knopf für diese Runde aus.

## Einführung und Spielregeln

Beim ersten Start zeigt die App, worum es geht: eine Beispielkarte ("Pizza") mit einem Beispielsatz, danach sechs Regeln. Ob die Einführung schon gezeigt wurde, steht im lokalen Speicher unter `forbiddenWords.intro`; das Tischgerät zeigt sie nicht. Die Regeln lassen sich jederzeit über das Fragezeichen oben rechts auf der Startseite öffnen. Die Texte stehen wie alle anderen in `GameText` (`intro_*`, `rule_1` bis `rule_6`), die Anzeige baut `showInfo()`.

Jedes Thema hat in der Themenauswahl eine kleine Strichzeichnung. Die Pfade stehen in `ICONS` in `src/game.html`, gezeichnet auf 24 × 24.

## Gratis und Premium

Gratis ist eine Kostprobe: 20 Karten aus jedem der acht Themen, zusammen 160. Alle anderen Karten öffnet ein einmaliger In-App-Kauf (kein Abo, keine Werbung). In der Gratis-Version sind alle Themen wählbar; die Themenauswahl sagt je Thema, wie viele Karten die Kostprobe davon enthält ("20 von 380 Karten"), darunter steht "Alle Karten freischalten".

Der Kaufbildschirm (`renderShop()`) stellt Kostprobe und Vollversion nebeneinander, gezählt in Begriffen, und zeigt darunter jedes Thema mit der Zahl aller seiner Karten. Alle Zahlen rechnet die Seite aus den Karten der gewählten Sprache aus. Im Spiel selbst heißt die Einheit weiter "Karte".

Der Kaufhinweis kommt auf dem Ergebnisbildschirm (`renderOffer()`): ab der dritten beendeten Partie (`OFFER_AFTER`), oder sofort, wenn alle freien Karten der aktuellen Auswahl gespielt sind und sich ab jetzt wiederholen. Ein Tipp darauf öffnet den Kaufbildschirm. Die Zahl der beendeten Partien steht im lokalen Speicher unter `forbiddenWords.games`; gezählt wird nur ohne Kauf und nur, wenn wirklich gespielt wurde.

Welche Karten zur Kostprobe gehören, bestimmt `GameLogic.taster(lang, perTheme)`: gleichmäßig über die Kartendatei jedes Themas verteilt, auf jedem Gerät dieselben, und nur Karten, die alle vier Altersgruppen kennen. So sind immer alle 160 im Spiel, egal wer mitspielt. Die Größe steht in `FREE_PER_THEME` in `src/game.html`. Kommen Karten dazu, verschiebt sich die Auswahl. Den Kauf erledigt `Store.swift` (StoreKit 2) mit dem Produkt `de.foxley.verbotenewoerter.premium` (Typ "Non-Consumable"). Den Preis legt App Store Connect fest, nicht der Code. Die Seite fragt bei jedem Start über `storeInfo`, was gekauft ist; die Antwort der App gilt, der lokale Merker `forbiddenWords.premium` überbrückt nur die ersten Millisekunden. Außerhalb der iOS-App (Web-Seite, Vorschau) gibt es keinen Store, dort ist nichts gesperrt.

Zum Testen ohne App Store Connect: in Xcode eine StoreKit-Konfigurationsdatei anlegen (File > New > File > StoreKit Configuration File), darin ein Non-Consumable mit der Produkt-ID oben, und sie im Schema unter Run > Options > StoreKit Configuration auswählen.

## Weitersagen und Bewertung

Auf dem Ergebnisbildschirm steht neben "Einstellungen ändern" der Link "Weitersagen". Er öffnet ein Blatt mit einem QR-Code, den die Person am Nebenplatz mit der Kamera scannt, und dem Knopf "Link teilen" (Teilen-Menü von iOS). Beides kommt aus der App: den Code zeichnet Core Image (`qrCode` in `GameView.swift`), die Seite braucht dafür keinen eigenen Code. Das Ziel steht in `SHARE_URL` in `src/game.html` und ist die Store-Seite der App (`https://apps.apple.com/app/id<Apple-ID>`). Solange dort nichts eingetragen ist, gibt es den Link nicht; im Browser gibt es ihn nie.

Nach der 2., 8. und 20. zu Ende gespielten Partie (`REVIEW_AT`) bittet die App Apple um die Sterne-Abfrage (`askReview`), zweieinhalb Sekunden nach dem Ergebnis. Ob die Abfrage wirklich erscheint, entscheidet Apple und begrenzt es auf wenige Male im Jahr. Die Zahl der gespielten Partien steht lokal unter `forbiddenWords.played`.

## Support, Datenschutz und Impressum

Am Ende von „Sprache, Tischgerät und mehr“ stehen unter „Hilfe & Rechtliches“ die Links „Datenschutz“ und „Impressum“. Sie führen auf die Rechtsseiten unter `https://foxley.eu/nogo/`, je Sprache eine (Quellen in `web/`, Veröffentlichung in `store/legal-deployment.md`). Die Ziele stehen in `LINKS` in `src/game.html`: entweder eine Adresse für alle Sprachen oder je Sprache eine (`{de:'https://…', en:'https://…'}`; eine Sprache ohne eigene Adresse bekommt die englische, sonst die deutsche). Ein Link ohne Ziel wird nicht angezeigt, und nur Adressen mit `https://` gelten. In der App öffnet der Link den Browser (Befehl `openLink` in `GameView.swift`), das Spiel bleibt, wo es ist.

In der iOS-App steht dort auch „Support“. Der Link öffnet einen E-Mail-Entwurf mit einem Betreff in der gewählten Spielsprache. Im Text stehen die installierte Version und Build-Nummer aus dem App-Bundle. Kann iOS den Entwurf nicht öffnen, zeigt die App die Supportseite in der gewählten Sprache im Browser.

## Geplant: Rückmeldungen zu Releases

Das Support-Tool soll jede Fehlermeldung mit dem konkreten Fix und der Version verknüpfen, die ihn enthält. Sobald diese Version veröffentlicht ist, soll das Tool eine Antwort im ursprünglichen E-Mail-Verlauf vorbereiten. Nach Freigabe geht die Antwort an die Person, die den Fehler gemeldet hat.

## Sprachen

Die App startet in der Sprache des Geräts, sonst auf Englisch. In den Einstellungen lässt sie sich umstellen. Mit der Sprache wechseln Texte, Themen, Teamnamen und Karten. Ein Tischgerät zeigt die Sprache des Spielgeräts.

Jede Sprache hat ihren eigenen Kartensatz. Deutsch ist die Vorlage mit 2.985 Karten (davon 160 in der Kostprobe). Die anderen Sprachen werden daraus übertragen, eine Sprache nach der anderen, und dabei angepasst: Die verbotenen Wörter sind das, was man in dieser Sprache zuerst sagen würde, und Karten, die nur in Deutschland funktionieren, bekommen ein Gegenstück aus dem jeweiligen Land oder fallen weg. Die rund 390 Karten, die jede Sprache schon hatte, bleiben. Stand: Englisch 2.721, Französisch 2.733, Spanisch 2.750 und Italienisch 2.801 Karten (in allen vier Sprachen alle acht Themen übertragen). Die englischen Karten sind britisches Englisch. `tools/add_cards.py` fügt neue Karten ein und lässt Begriffe aus, die es in der Sprache schon gibt.

Die neuen Kartensätze enthalten keine Markennamen und nur gemeinfreie Werke. Der deutsche Satz enthält noch Marken und Werktitel (zum Beispiel in `cards/de/f.txt` und `cards/de/i.txt`).

## Karten, Altersgruppen und Themen

Vor dem Spiel wird gewählt, wer mitspielt: Kinder (8 bis 11), Jugendliche (12 bis 15), junge Erwachsene (16 bis 25), Erwachsene (ab 26). Es kommen nur Karten, deren Begriff **alle** gewählten Gruppen kennen. Voreingestellt sind Jugendliche, junge Erwachsene und Erwachsene. Die Themen zeigen, wie viele Karten für die Auswahl übrig bleiben.

Karten wiederholen sich so spät wie möglich. Das Gerät merkt sich je Sprache die Reihenfolge der gespielten Karten, auch über mehrere Abende: Zuerst kommen Karten, die noch nie dran waren, danach die, die am längsten nicht gespielt wurden.

Die Karten vermeiden Fremdbezeichnungen für Völker, abwertende Wörter für Menschen und Berufsbezeichnungen, die nur ein Geschlecht meinen, wo es ein gebräuchliches neutrales Wort gibt.

## Teams und Spielernamen

Jedes Team bekommt bei jedem Start der App einen zufälligen Namen aus einer Liste der gewählten Sprache. Jeder Name lässt sich überschreiben.

Pro Team lassen sich Namen eintragen (freiwillig, bis zu zwölf). Ab drei Namen erscheint zwischen den ersten beiden Teamkarten ein runder Knopf, der alle Namen zufällig und gleichmäßig auf die Teams verteilt (`mixTeams()`): auch die Reihenfolge im Team, jedes Mal mit anderen Gruppen als zuvor, und ein paar Sekunden lang mit "Rückgängig". Am schnellsten: alle Namen in ein Team tippen, dann mischen. Mit Namen zeigt die App, wer erklärt: Die Namen eines Teams wechseln sich in der Reihenfolge der Schildchen ab. Ein Schildchen lässt sich ziehen: an eine andere Stelle im Team oder in ein anderes Team. Das × entfernt es.

Die Spielernamen bleiben auf dem Gerät gespeichert. Ist ein Tischgerät verbunden, gehen über die verschlüsselte Verbindung genau die Namen dorthin, die es anzeigt: wer gerade erklärt, wer als Nächstes dran ist und am Ende das Siegerteam. Die vollständigen Teamlisten verlassen das Spielgerät nicht.

## iOS-App

Am Mac `ios/VerboteneWoerter.xcodeproj` in Xcode öffnen, unter "Signing & Capabilities" das Team wählen, iPhone anschließen und starten. Die App braucht weder Mikrofon noch Internet (nur der Kauf und das Wiederherstellen brauchen den App Store). Nur für ein Tischgerät fragt sie nach dem Zugriff auf das lokale Netzwerk.

Die App zeigt das Spiel in einer Web-Ansicht (`GameView.swift`), die den ganzen Bildschirm füllt. Abstand zu Statusleiste und Home-Balken hält die Seite selbst, über `--safe-top` und `--safe-bottom`, die `tools/build.py` in die gebaute Seite schreibt. Töne und Vibration sind nativ (`SoundBox.swift`) und auch bei stummgeschaltetem iPhone zu hören. Die Verbindung zu einem zweiten Gerät liegt in `PeerLink.swift`, der Kauf in `Store.swift`. Die fünf Sprachen sind in `Info.plist` eingetragen (`CFBundleLocalizations`). Den Satz, mit dem iOS nach dem Zugriff auf das lokale Netzwerk fragt, gibt es je Sprache in `ios/VerboteneWoerter/<Sprache>.lproj/InfoPlist.strings`.

## Breite Bildschirme und faltbare iPhones

Jeder Bildschirm des Spiels besteht aus zwei Bereichen (`.pane.a`, `.pane.b`). Auf einem Handy merkt man davon nichts, dort ist alles eine Spalte. `applyShape()` in `src/game.html` entscheidet nach Größe und Falz:

- **Breit und quer** (iPad quer, aufgeklapptes iPhone Duo; ab 700 Punkten Breite): die Bereiche stehen nebeneinander (`#app.cols`). Start: Teams links, Einstellungen und Startknopf rechts. Runde: Karte links, Zeit und Knöpfe rechts. Tischgerät: Anzeige links, Buzzer rechts.
- **Halb aufgeklappt wie ein Buch** (Falz senkrecht): dasselbe, aber die Bereiche enden genau an der Falz (`#app.folded`).
- **Halb aufgeklappt wie ein Laptop** (Falz waagerecht): ein Bereich über der Falz, einer darunter (`#app.rows`). Als Tischgerät zeigt die obere Hälfte Punktestand, Zeit und Karte, die untere ist der Buzzer. Beim Erklären steht die Karte oben, Zeit und Knöpfe liegen unten.

Auf großen Bildschirmen (iPad) wird dasselbe Bild größer gezeigt: Alle Maße im Stylesheet stehen in `rem`, und `applyShape()` setzt die Schriftgröße der Wurzel passend zur Fläche (höchstens das 1,6-Fache; bei aktiver Falz nie). Im Querformat ohne Falz stehen beide Bereiche der Startseite mittig.

Dialoge liegen bei aktiver Falz nie quer darüber, sie nehmen die rechte oder die untere Hälfte. Längere Blätter (Einstellungen, Spielregeln, Angebot) beginnen in Laptop-Haltung oben; was quer über der Falz läge, rutscht darunter (`flowSheets()`). Passen die verbotenen Wörter nicht auf eine Karte, werden sie kleiner gesetzt (`fitCard()`).

Wo die Falz ist, sagt die App: `GameWebView` in `GameView.swift` liest das Scharnier (`UIHingeInteraction`) und den Falz-Bereich (`reservedRegions(kind: .division)`, beides ab iOS 27.1) und meldet es über `NativeBridge.onFold({posture, fold})`. Die Seite fragt beim Start mit `foldInfo` danach. Ein Gerät wird nirgends am Namen erkannt. Damit die App auf dem iPhone Duo beide Displays füllt, muss sie mit Xcode 27.1 oder neuer gebaut sein; ältere Builds laufen dort in iPhone-Größe.

Getestet ist das nur im Browser mit nachgestellter Falz (`tools/test_table.py`), nicht auf einem iPhone Duo.

## Tischgerät

Ein zweites iPhone oder iPad liegt auf dem Tisch und dient als Buzzer. Es zeigt Zeit, Punktestand und die Karte der Runde. Drückt jemand den Buzzer, bleibt die Zeit stehen und der Tisch entscheidet gemeinsam: ein Verstoß (ein Punkt Abzug), richtig geraten (ein Punkt) oder nichts (weiterspielen). Das Tischgerät hat außerdem einen Pause-Knopf. Runde oder Spiel beenden kann nur das Spielgerät.

Das ratende Team darf das Tischgerät nicht einsehen. Liegt es für alle sichtbar, blendet "Karte verbergen" die Karte aus.

Einrichten: Auf dem Spielgerät "Zweites Gerät als Buzzer verwenden" einschalten. Auf dem zweiten Gerät die App öffnen und "Dieses Gerät als Tischgerät verwenden" antippen. Das Tischgerät zeigt einen vierstelligen Code, das Spielgerät fragt "Tischgerät 4821 verbinden?". Erst nach "Verbinden" bekommt das Tischgerät Daten. Die Geräte verbinden sich direkt über MultipeerConnectivity (WLAN oder Bluetooth), verschlüsselt, ohne Internet und ohne Server.

Wer beitreten darf, entscheidet die Seite (`onPeerRequest()`, `askJoin()` in `src/game.html`), `PeerLink.swift` hält die Anfrage so lange offen:

- Die Verschlüsselung schützt die Verbindung, sagt aber nicht, wer am anderen Ende ist. Dafür ist der Code da: Das Tischgerät schickt ihn mit seiner Anfrage, die Runde vergleicht ihn. Das ist eine Bestätigung durch die Spielenden, keine kryptografische Prüfung.
- Es ist immer nur ein Tischgerät verbunden. Weitere Anfragen lehnt das Spielgerät ab.
- Ein bestätigtes Tischgerät ist dem Spielgerät zwölf Stunden lang bekannt (`forbiddenWords.tables`, bis zu vier Geräte; ältere Einträge werden beim nächsten Start oder der nächsten Anfrage gelöscht) und kommt nach einer Unterbrechung ohne Frage zurück, auch mitten in einer Runde. Erkannt wird es an einer zufälligen Kennung, die das Tischgerät einmal erzeugt (`forbiddenWords.tableId`) und mit der Anfrage schickt. Der Code ist bei jedem Start des Tischgeräts neu.
- Mitten in einer laufenden Runde wird niemand gefragt; die Frage kommt, sobald die Runde vorbei ist.
- Ein abgelehntes Gerät bleibt draußen, seine weiteren Anfragen sieht niemand. Erst wenn "Zweites Gerät als Buzzer verwenden" aus- und wieder eingeschaltet wird, fragt das Spielgerät erneut.
- Was mit einer Anfrage ankommt, wird wie jede fremde Eingabe geprüft (vier Ziffern, eine hexadezimale Kennung), in Swift und auf der Seite.

Getestet ist das im Browser mit nachgestelltem Verbindungsteil (`tools/test_table.py`), nicht mit zwei echten Geräten.

## Rundenende und Spielende

Am Ende jeder Runde zeigt das Spielgerät alle Karten der Runde. Ein Tipp auf eine Karte ändert ihre Wertung. Die Karte, die beim Ablauf der Zeit gerade dran war, steht als letzte in der Liste: "offen", ohne Punkt. Wurde sie in letzter Sekunde noch erraten oder fiel ein verbotenes Wort, lässt sich das dort nachtragen. Am Ende feiert die App das Siegerteam absichtlich maßlos, das Tischgerät feiert mit. Wer "Bewegung reduzieren" eingeschaltet hat, sieht das Ergebnis ohne Animation.

## Entwickeln

Alle Befehle im Mac-Terminal im Repo-Ordner:

```sh
python3 tools/cards.py        # Karten aus cards/ prüfen und in src/game.html schreiben
python3 tools/build.py        # web/index.html und die App-Kopie neu erzeugen
python3 tools/test_table.py   # Spielgerät und Tischgerät im Browser simulieren (braucht Playwright)
python3 tools/make_assets.py  # Töne neu erzeugen
```

Das App-Icon liegt im [Xcode-Asset-Katalog](ios/VerboteneWoerter/Assets.xcassets/AppIcon.appiconset/icon.png).

### Karten ergänzen

Eine Zeile pro Karte in `cards/<Sprache>/<Thema>.txt` (`a` Alltag, `i` Internet, `f` Film und Musik, `s` Schule und Sport, `n` Natur, `e` Essen, `o` Orte, `b` Berufe und Menschen):

```
Begriff|Wort1,Wort2,Wort3,Wort4,Wort5|Altersgruppen
```

Die wichtigsten verbotenen Wörter zuerst, weil bei der Einstellung "3 Wörter" nur die ersten drei gelten. Die Altersgruppen sind Buchstaben: `k` Kinder, `j` Jugendliche, `y` junge Erwachsene, `e` Erwachsene. Ohne Angabe passt die Karte für alle. `cards.py` lehnt doppelte Begriffe, Karten ohne fünf Wörter und Allerweltswörter als verbotenes Wort ab.

Die Altersangaben sind eine Einschätzung, keine erhobenen Daten.

### Texte und Sprachen

Alle Texte stehen in `src/game.html` im Block `GameText`, je Sprache ein Abschnitt mit denselben Schlüsseln. Eine neue Sprache braucht dort einen Abschnitt, einen Eintrag in `LANGS`, einen Kartenordner, einen Eintrag in `LANGUAGES` in `tools/cards.py` und in `CFBundleLocalizations` in `Info.plist`, dazu eine `InfoPlist.strings` (in Xcode zum Projekt hinzufügen).
