# Tastatur: Kürzel und Suche

[Inhalt](index.md)

## Kürzel (KeyTips)

Jeder Tab und jeder Befehl im Ribbon hat ein Kürzel: ein oder zwei Buchstaben, mit denen er sich per Tastatur auslösen lässt.

1. **Alt** drücken und loslassen (ohne andere Taste dazwischen). Buchstaben erscheinen an den Tabs, Ziffern an der Schnellzugriffsleiste und **Q** am Suchfeld.

   ![Kürzel der Kopfzeile](../images/de/keytips.png)

2. Den Buchstaben eines Tabs tippen. Der Tab öffnet sich und zeigt die Kürzel seiner Befehle.

   ![Kürzel des Tabs Karte](../images/de/keytips_tab.png)

3. Das Kürzel eines Befehls tippen. Buttons werden ausgeführt, Menüs öffnen sich, Felder wie Maßstab oder Schrift bekommen den Tastaturfokus.

| Taste | Wirkung |
|---|---|
| Alt (drücken und loslassen) | Kürzel zeigen oder wieder ausblenden |
| 1 – 9 | Befehl der Schnellzugriffsleiste |
| Q | Befehlssuche |
| Esc | eine Ebene zurück |
| Rücktaste | letzten Buchstaben eines zweistelligen Kürzels löschen |
| Mausklick, anderes Fenster | Kürzel beenden |

Alt zusammen mit einem Buchstaben (zum Beispiel Alt+P) öffnet wie gewohnt die Menüs von QGIS. Eingeklappte Gruppen in einem schmalen Fenster bekommen ein eigenes Kürzel, das die Gruppe öffnet; die Kürzel der Befehle bleiben dieselben.

## Kürzel anpassen

Die Seite **Tastatur** der Ribbon-Einstellungen (**Einstellungen …** im Rechtsklick-Menü oder im Menü ▾) zeigt eine Liste aller Kürzel.

![Kürzel anpassen](../images/de/keytip_dialog.png)

- **Filter** findet Einträge nach Name, Tab oder Kürzel.
- Doppelklick in die Spalte **Eigenes** und ein oder zwei Buchstaben eingeben. Leer lassen bedeutet wieder automatisch.
- Die übrigen Kürzel derselben Ebene passen sich an. Konflikte stehen unter der Liste.
- **Alle zurücksetzen** entfernt alle eigenen Kürzel.
- Schnellzugriff (1–9) und Suche (Q) sind fest.

Eigene Kürzel gehören zur Anordnung, siehe [Ribbon anpassen](customize.md).

## Befehlssuche

Das Feld **Befehl suchen** rechts in der Kopfzeile findet Befehle nach Name, Beschreibung oder Ort im Ribbon, dazu Befehle aus den Menüs und Werkzeugleisten von QGIS (auch aus deren Dropdowns), die nicht im Ribbon stehen, die Funktionen des Ribbons selbst und alle Werkzeuge des Werkzeugkastens samt eigener Skripte und Modelle.

![Befehlssuche](../images/de/search.png)

- Öffnen: in das Feld klicken, oder **Alt**, dann **Q**.
- Solange das Feld leer ist, zeigt es unter **Zuletzt verwendet** die letzten acht Befehle, die über Ribbon, Suche, Schnellzugriff oder Kürzel ausgelöst wurden. Tippen ersetzt die Liste durch die Treffer.
- In einem schmalen Fenster wird das Feld schmaler und zuletzt zu einer Lupe; ein Klick darauf oder **Alt**, dann **Q** klappt das Feld über den Tabs auf.
- Jeder Treffer zeigt, wo der Befehl steht (zum Beispiel *Analyse › Werkzeuge*). Befehle aus den QGIS-Menüs sind mit *QGIS:* gekennzeichnet, Befehle ohne Platz im Ribbon (etwa **Eigenschaften: Metadaten** oder **Projekteigenschaften: KBS**) mit *Befehlsvorrat*. Ein QGIS-Untermenü wie **Zuletzt verwendet** öffnet sich unter dem Suchfeld. Der Ort steht gedämpft neben dem Namen; ist die Liste zu schmal, wird der Ort gekürzt, nie der Name.
- Funktionen des Ribbons stehen mit dem Ort *Ribbon*: zum Beispiel findet *anpassen* **Ribbon anpassen**, *dunkel* den dunklen Modus unter *Ribbon › Darstellung*, dazu Anordnungen, **Klassische QGIS-Oberfläche** und die Anleitung.
- **Neues Skript**, **Neues Modell** und ihre Nachbarn (Skript aus Vorlage, öffnen, zum Werkzeugkasten hinzufügen) stehen im Tab **Analyse**, Gruppe **Werkzeuge**, im Dropdown **Skripte und Modelle** und sind über die Suche zu finden.
- Werkzeuge des Werkzeugkastens stehen mit *Werkzeugkasten › Anbieter › Gruppe* in der Liste, nach den Befehlen des Ribbons und der QGIS-Menüs; eigene Skripte und Modelle vor den übrigen Werkzeugen. Ein Treffer öffnet den Dialog des Werkzeugs. Gefunden wird auch der englische interne Name oder ein Stichwort (zum Beispiel *fix* für **Geometrien reparieren**), auch wenn das Werkzeug im Ribbon liegt. Neue und gelöschte Skripte berücksichtigt die Suche sofort.
- **Eingabe** führt den ersten Treffer aus, die Pfeiltasten wählen einen anderen.
- **Esc** leert das Feld und kehrt zur Karte zurück.
- Groß- und Kleinschreibung spielen keine Rolle. Umlaute lassen sich als ae, oe, ue und ss eingeben.

## Tastenkürzel

Die Seite **Tastatur** der Ribbon-Einstellungen zeigt die Tastenkürzel von QGIS (zum Beispiel Strg+S) und ändert sie. Es gibt nur eine Liste: Das Ribbon liest die Tastenkürzel aus QGIS und speichert Änderungen dort, **Einstellungen › Tastenkürzel** von QGIS zeigt also dieselben Tasten.

- Der Reiter **Allgemein** zeigt die Tastenkürzel des Hauptfensters, **Georeferenzieren** die, die nur beim Georeferenzieren gelten (P, W), und **Layout** die des Layoutfensters (nur solange ein Layoutfenster offen ist).
- Jede Zeile zeigt Befehl, Tastenkürzel, Standard von QGIS, den Ort im Ribbon und die Herkunft (QGIS, Plugin oder Ribbon). Das Suchfeld findet Befehle nach Name oder Tastenkürzel; die Auswahl darüber zeigt die vergebenen Tastenkürzel, alle Befehle, die im Ribbon oder nur Konflikte.
- Eine Taste, die im selben Fenster doppelt vergeben ist, ist rot markiert; gelb heißt, dass einer der beiden Befehle nur in einem besonderen Modus wie dem Georeferenzieren gilt.
- **Ändern …** (oder Doppelklick) nimmt eine neue Taste auf und sagt sofort, ob sie belegt ist. Ist sie belegt, fragt das Ribbon und nimmt sie dann dem anderen Befehl weg. **Entfernen** löscht das Tastenkürzel, **Standard** stellt das von QGIS wieder her. Gespeichert wird mit **OK**, **Abbrechen** verwirft die Änderungen.
- Auch Befehle des Ribbons, die QGIS nicht als Aktion kennt (Verarbeitungswerkzeuge, eigene Dropdowns, manche Plugin-Befehle), bekommen ein Tastenkürzel. QGIS führt sie dann als *qgis_ribbon_…*; der Tooltip im Ribbon zeigt die Taste.
- **Exportieren** speichert alle oder nur die geänderten Tastenkürzel als Datei im Format des QGIS-Dialogs; **Importieren …** liest eine solche Datei (auch eine aus QGIS), zeigt die Änderungen und merkt sie für **OK** vor.
- **Tastenkürzel von QGIS …** öffnet den Dialog von QGIS; danach wird die Liste neu gelesen.
- **KeyTips zeigen, wenn Alt gedrückt und losgelassen wird** schaltet die Kürzel (Alt) aus und ein; **Kürzel anpassen** öffnet ihre Liste.

Beim Speichern einer Anordnung werden die Tastenkürzel mitgespeichert, die vom Standard abweichen. Wird eine Anordnung mit anderen Tastenkürzeln geladen, zeigt das Ribbon die Unterschiede und fragt, ob sie übernommen werden sollen; Tastenkürzel gelten für ganz QGIS, nicht nur für das Ribbon.

## Weitere Tasten

| Taste | Wirkung |
|---|---|
| Strg+F1 | Ribbon minimieren oder wieder zeigen |
| F1 im Editor | diese Anleitung |
| Alt+↑ / Alt+↓ in der Attributtabelle | vorige oder nächste Zeile: Objekt auswählen, hinzoomen, aufblinken lassen (siehe [Weitere Werkzeuge](tools.md)) |

Die Tastenkürzel von QGIS (zum Beispiel Strg+S, Strg+Z) gelten weiter. Die Tooltips im Ribbon zeigen das Tastenkürzel eines Befehls; geändert wird es auf der Seite Tastatur (siehe oben).

## Auf dem Mac

Das Ribbon verwendet die Mac-Tasten. Tooltips und Meldungen zeigen sie mit ihren Symbolen.

| Windows, Linux | Mac |
|---|---|
| Strg (Strg+Z, Strg+X …) | ⌘ Befehl (⌘Z, ⌘X …) |
| Alt für die Kürzel | ⌥ Wahl, drücken und loslassen |
| Strg+F1, Ribbon minimieren | ⌥⌘T |
| Strg+Y, Wiederholen im Editor | ⇧⌘Z |
| Strg+Q, in den Schnellzugriff im Editor | ⌃Q (Control), weil ⌘Q QGIS beendet |
| Entf im Editor | ⌫ |

Die Menüleiste steht auf dem Mac oben am Bildschirmrand; **QGIS-Menüleiste ausblenden** gibt es dort deshalb nicht.
