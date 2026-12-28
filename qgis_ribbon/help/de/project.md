# Projektansicht

Der Knopf **Projekt** steht ganz links vor den Tabs, in der Akzentfarbe des Designs. Ein Klick öffnet eine Vollfläche über der Karte und den Bedienfeldern, mit einer Seitenleiste links. Die Karte und die Bedienfelder bleiben dabei unberührt: **Zurück zur Karte**, **Esc**, ein zweiter Klick auf den Knopf oder ein Klick auf einen Tab schließen die Ansicht, und alles ist wieder da, wie es war.

Die Schnellzugriffsleiste (Neu, Öffnen, Speichern) und das QGIS-Menü **Projekt** bleiben wie sie sind. Die Ansicht ist zusätzlich.

## Seiten

| Seite | Inhalt |
|---|---|
| **Start** | Neues Projekt, Neu aus Vorlage, Projekt öffnen; rechts die Liste **Zuletzt geöffnet** |
| **Vorlagen** | Projektvorlagen aus dem Vorlagenordner von QGIS; ein Klick legt ein neues Projekt daraus an |
| **Speichern** | Speichern, Speichern unter, Projekt zurücknehmen, Projekt schließen; darüber Dateiname und Zeitpunkt des letzten Speicherns |
| **Eigenschaften** | Titel, Datei, Koordinatenbezugssystem und Zahl der Layer; Knopf **Projekteigenschaften** |
| **Ausgabe** | Karte als PDF oder Bild, Projekt als DXF, Layout-Verwaltung |
| **Einstellungen** | Ribbon-Einstellungen, Ribbon anpassen, QGIS-Optionen |
| **Info** | Version des Ribbons, Anleitung, QGIS-Hilfe |

Knöpfe, die einen Dialog öffnen, schließen die Ansicht zuerst, damit der Dialog nicht darunter erscheint.

## Zuletzt geöffnet

Die Liste nimmt die zuletzt verwendeten Projekte von QGIS auf, mit Vorschaubild (wenn QGIS eines abgelegt hat, sonst ein Platzhalter), Titel, Pfad und Datum (heute, gestern oder das Datum). Angeheftete Projekte stehen oben und tragen die Marke **Angeheftet**.

- **Suchen:** das Feld über der Liste filtert nach Titel und Pfad, jedes Wort muss vorkommen.
- **Öffnen:** Doppelklick oder Eingabetaste. Bei ungespeicherten Änderungen fragt QGIS vorher, ob gespeichert, verworfen oder abgebrochen wird.
- **Rechtsklick:** Öffnen, Im Ordner zeigen, Oben anheften oder Lösen, Aus Liste entfernen, Pfad kopieren. Die Entf-Taste entfernt den gewählten Eintrag aus der Liste (die Datei bleibt).
- **Fehlende Dateien** sind grau und tragen den Hinweis **Datei nicht gefunden**; ein Klick darauf zeigt den Knopf **Aus Liste entfernen**. Die Prüfung läuft im Hintergrund und blockiert die Oberfläche auch bei Netzlaufwerken nicht.

Die Liste ist die von QGIS: Anheften und Entfernen wirken auch auf der Startseite von QGIS.

## Beim Start anzeigen

Startet QGIS ohne Projekt, öffnet das Ribbon die Seite **Start** automatisch. Das lässt sich unter **Ribbon-Einstellungen › Allgemein › Projektansicht zeigen, wenn QGIS ohne Projekt startet** ausschalten. Wird ein Projekt von der Befehlszeile oder aus einer Sitzung geladen, bleibt die Ansicht zu. Die Willkommensseite von QGIS bleibt unangetastet.

## Reiter „Projekt“ abschalten

Wer das Ribbon lieber ohne den Reiter „Projekt“ nutzt, nimmt unter **Ribbon-Einstellungen › Allgemein** das Häkchen bei **Reiter „Projekt“ zeigen** weg und bestätigt mit OK. Das Ribbon wird ohne den Knopf und ohne die Projektansicht neu aufgebaut; Neu, Öffnen und Speichern bleiben in der Schnellzugriffsleiste. Beim Wiedereinschalten ist alles wieder da; Zuletzt-Liste und angeheftete Projekte bleiben unberührt.

## Bedienung mit der Tastatur

Der Tab-Fokus bleibt in der Ansicht. Pfeiltasten wechseln die Seite in der Seitenleiste und die Einträge der Listen, die Eingabetaste öffnet, **Esc** schließt.
