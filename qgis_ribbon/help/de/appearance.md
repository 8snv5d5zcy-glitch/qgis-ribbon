# Darstellung

[Inhalt](index.md)

Die Seite **Darstellung** der Ribbon-Einstellungen (**Einstellungen …** im Rechtsklick-Menü des Ribbons oder im Menü ▾ der Schnellzugriffsleiste) steuert das Aussehen. Änderungen wirken sofort, **Abbrechen** nimmt sie zurück.

![Menü Darstellung](../images/de/appearance_menu.png)

| Eintrag | Wirkung |
|---|---|
| Automatisch (wie QGIS) | hell oder dunkel, je nach QGIS-Thema |
| Hell, Dunkel | fester Modus |
| Akzent Moos, Kobalt, Bernstein | Farbe des gewählten Tabs, der Hervorhebungen und Buttons |
| Eigene Icons | die Icons des Ribbons; ausgeschaltet nimmt das Ribbon die QGIS-Icons |
| Animationen | kurze Übergänge, zum Beispiel beim Tabwechsel |
| Kontur für ganz QGIS | Bedienfelder, Layerbaum, Menüleiste und Statusleiste im selben Stil wie das Ribbon, Rollbalken aller Fenster (auch der Attributtabelle) in der Akzentfarbe |

![Ribbon im dunklen Modus](../images/de/dark.png)

Mit **Kontur für ganz QGIS** folgt das ganze Fenster dem Ribbon:

![QGIS mit Kontur für ganz QGIS im dunklen Modus](../images/de/dark_window.jpg)

Im dunklen Modus bekommen dabei auch die Knöpfe in QGIS-Dialogen dunkle Flächen (zum Beispiel die Operator-Knöpfe im Ausdruckseditor), und die Hinweis-Symbole rechts am Layer im Layerbaum (etwa „Filter aktiv“ oder „temporärer Layer“) werden aufgehellt.

Ausschalten stellt den vorherigen Stil von QGIS genau wieder her. Im Hochkontrastmodus von Windows nimmt das Ribbon die Systemfarben.

## Beschriftungen: Ribbon-Namen oder QGIS-Namen

Viele Befehle heißen im Ribbon kürzer oder anders als in QGIS, damit die Buttons schmal bleiben. Wer die Namen aus den QGIS-Menüs gewohnt ist, wählt auf der Seite **Allgemein** der Ribbon-Einstellungen unter **Beschriftungen**:

| Einstellung | Auf den Buttons steht |
|---|---|
| Ribbon-Namen | der Name des Ribbons (Standard) |
| QGIS-Namen | der Name aus QGIS, wie in Menüs und Werkzeugleisten |
| QGIS-Namen (gekürzt) | der Name aus QGIS; sehr lange Namen in einer kürzeren Form |

Der Tooltip nennt immer auch den anderen Namen („QGIS: …“ oder „Ribbon: …“), und die Befehlssuche findet einen Befehl unter allen seinen Namen. Tabs, Gruppen, Galerien und Befehle, die es nur im Ribbon gibt, behalten ihren Namen.

Manche QGIS-Namen sind so lang, dass sie das Ribbon breiter machen. Die Einstellungsseite zeigt, wie viele es sind, und bietet dann **Gekürzte QGIS-Namen verwenden** an. Das Ribbon wird nach **OK** neu aufgebaut, auch in den Layout-Fenstern.

## QGIS-Menüleiste ausblenden

Das Ribbon enthält die Befehle der Menüleiste. Wer den Platz für die Karte braucht, wählt **QGIS-Menüleiste ausblenden** auf der Seite **Allgemein** der Ribbon-Einstellungen. Die Menüs bleiben erreichbar:

- über den Knopf **☰** ganz links in der Kopfzeile des Ribbons (alle Menüs der Menüleiste, auch die von Plugins),
- mit **Alt+Buchstabe** wie bisher (zum Beispiel Alt+J für Projekt),
- über die Befehle **QGIS-Menüs** und **Menü Projekt**, **Menü Einstellungen** … im Editor, die sich in eigene Gruppen oder die Schnellzugriffsleiste legen lassen.

Auf dem Mac steht die Menüleiste oben am Bildschirmrand, der Eintrag fehlt dort. Tastenkürzel wie Strg+S bleiben aktiv. Erneutes Wählen blendet die Menüleiste wieder ein. QGIS merkt sich die Einstellung; in der klassischen QGIS-Oberfläche und nach dem Abschalten des Plugins ist die Menüleiste immer da.

## Klassische QGIS-Oberfläche

**Klassische QGIS-Oberfläche** auf der Seite **Allgemein** der Ribbon-Einstellungen baut das Ribbon ab und bringt die Werkzeugleisten von QGIS so zurück, wie sie waren. QGIS merkt sich das für den nächsten Start.

Zurück zum Ribbon geht es über **Ansicht › Ribbon-Oberfläche** in der Menüleiste von QGIS.

Auch Deaktivieren oder Deinstallieren des Plugins stellt die Werkzeugleisten und die Fensteraufteilung von QGIS wieder her.
