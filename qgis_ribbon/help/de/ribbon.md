# Mit dem Ribbon arbeiten

[Inhalt](index.md)

![Das Ribbon mit dem Tab Karte](../images/de/tab_map.png)

Das Ribbon besteht aus der **Kopfzeile** (Schnellzugriffsleiste, Tabs, Befehlssuche, Knöpfe zum Minimieren und für die Hilfe) und der **Ribbon-Fläche** mit den Gruppen des gewählten Tabs.

## Tabs

| Tab | Gruppen |
|---|---|
| Karte | Zwischenablage, Navigieren, Layer, Auswahl, Abfragen, Beschriftung |
| Einfügen | Projekt, Neue Layer, Stile, Favoriten |
| Analyse | Geoverarbeitung, Werkzeuge |
| Ansicht | Verknüpfen, Fenster, Barrierefreiheit, Navigation |
| Bearbeiten | Zwischenablage, Bearbeitung, Einrasten, Konstruktion, Formen, Objekte, Auswahl, Werkzeuge, Höhe |
| Bilddaten | Ausrichten, Analyse |
| Teilen | Paket, Speichern als, Ausgabe |
| Erweiterungen | Befehle installierter Plugins, siehe [Erweiterungen](extensions.md) |

![Der Tab Bearbeiten](../images/de/tab_edit.png)

Beginnt die Bearbeitung eines Layers, wechselt das Ribbon zum Tab **Bearbeiten**. Aus einem eigenen Tab (siehe [Ribbon anpassen](customize.md)) wechselt es nicht; dort bleibt Ihr Arbeitsablauf stehen.

In **Bearbeitung** wirken **Bearbeiten**, **Speichern** und **Verwerfen** nur auf den aktiven Layer; nach Speichern oder Verwerfen bleibt die Bearbeitung an. **Alle speichern** und **Alle verwerfen** wirken auf alle Layer in Bearbeitung. Vor dem Verwerfen kommt eine Rückfrage.

**Konstruktion › Erweiterte Digitalisierung** schaltet die Konstruktionshilfen ein oder aus (Abstand, Winkel, Koordinaten beim Digitalisieren). Der Schalter ist bedienbar, solange ein Werkzeug aktiv ist, das sie unterstützt, etwa **Erstellen** oder **Ändern**. Das Panel öffnet sich dabei nicht; **Konstruktionspanel** im Dropdown des Buttons blendet es ein oder aus, ohne die Hilfen ein- oder auszuschalten.

**Formen** enthält die Formwerkzeuge von QGIS: die Dropdowns **Kreis**, **Ellipse**, **Rechteck** und **Regelmäßiges Polygon** mit je allen Varianten (zum Beispiel *Kreis aus 3 Punkten* oder *Rechteck aus Ausdehnung*) und **Kreiskette nach Radius**. Die Werkzeuge sind bedienbar, solange **Erstellen** auf einem Linien- oder Flächenlayer läuft; die Wahl stellt die Digitalisiertechnik auf Form. Das Dropdown zeigt das Icon der gewählten Form. **Mit Segmenten digitalisieren** im Dropdown **Digitalisiertechnik** schaltet zurück auf gerade Segmente.

**Einrasten** zeigt die Einstellungen der QGIS-Einrastleiste einzeln: **Einrasten** schaltet das Einrasten ein oder aus, **Einrastoptionen** im Dropdown öffnet die ganze Leiste. Daneben stehen **Modus** (aktiver Layer, alle Layer, erweiterte Konfiguration), das Dropdown **Einrasttyp** mit Häkchen für Stützpunkte, Segmente, Flächen, Schwerpunkte, Segmentmitten und Linienendpunkte (mehrere zugleich) und **Toleranz** mit ihrer Einheit. Die kleinen Icons schalten Spurverfolgung, Selbsteinrasten und das Einrasten auf Schnittpunkte. Die Einstellungen gehören zum Projekt; Änderungen in der QGIS-Leiste oder beim Laden eines Projekts zeigt der Ribbon sofort an. Bei erweiterter Konfiguration legen Sie Typ und Toleranz je Layer in den Einrastoptionen fest; die Felder im Ribbon sind dann grau.

Weitere Einrast-Einstellungen stehen im Editor (**Ribbon anpassen**) zur Auswahl und lassen sich in jede Gruppe ziehen: die Einrasttypen als einzelne Schalter, **Überschneidungen**, **Toleranzeinheit**, **Maßstabsabhängiges Einrasten** mit kleinstem und größtem Maßstab, **Versatz der Spurverfolgung** und **Erweiterte Einrastkonfiguration**. Den Versatz speichert QGIS nicht im Projekt.

## Kontext-Tabs

Manche Tabs erscheinen nur, wenn sie zum aktiven Layer im Bedienfeld Layer passen. Sie stehen rechts in einem farbigen Rahmen mit dem Namen ihres Kontexts:

- **Vektorlayer:** Darstellung, Beschriftung, Daten
- **Tabelle** (Layer ohne Geometrie): Daten
- **Rasterlayer**, **Vektorkacheln**, **Punktwolke**, **Netz:** Darstellung
- **Gruppe** (eine Gruppe im Bedienfeld Layer gewählt): Darstellung
- **Attributtabelle** (zuletzt wurde eine Attributtabelle benutzt, als Fenster oder angedockt): Attributtabelle

Der Tab **Attributtabelle** erscheint, sobald eine Attributtabelle den Fokus hat. Das Ribbon wechselt nicht von selbst dorthin; ein Klick auf den Tab genügt. Seine Gruppen **Bearbeiten**, **Auswahl**, **Karte**, **Felder** und **Filter** wirken auf die zuletzt benutzte Tabelle und ihren Layer, nicht auf den aktiven Layer im Bedienfeld Layer. Ein Klick in die Karte oder die Layerliste blendet den Tab wieder aus.

Sind im Bedienfeld Layer mehrere Layer gewählt, sind die Befehle grau, die nur auf einen Layer wirken (Layereigenschaften, Symbolisierung, Beschriftung, Felder). Attributtabelle öffnen und Bearbeiten bleiben bedienbar; QGIS wendet sie auf alle gewählten Layer an.

![Kontext-Tab Darstellung eines Vektorlayers](../images/de/contextual.png)

**Darstellung** hat in jedem Kontext dieselben ersten Gruppen:

- **Sichtbarkeitsbereich:** größter und kleinster Maßstab, in dem der Layer gezeichnet wird.
- **Effekte:** Deckkraft und Mischmodus des Layers mit den Layern darunter (zum Beispiel *Multiplizieren* für ein Relief unter einer Karte). **Objekt-Mischmodus** (nur Vektorlayer) mischt die Objekte des Layers untereinander.
- **Vergleichen:** **Wischen** ist ein Kartenwerkzeug: Mit gedrückter Maustaste über die Karte ziehen, hinter der Kante ist der Layer ausgeblendet und gibt den Blick auf die Layer darunter frei. Die Zugrichtung bestimmt, ob die Kante senkrecht oder waagerecht liegt; beim Loslassen ist der Layer wieder ganz zu sehen. **Flimmern** blendet den Layer im eingestellten Takt (Millisekunden) aus und ein, bis es wieder ausgeschaltet oder ein anderer Layer gewählt wird. Beides ändert weder die Layerliste noch das Projekt.

Danach folgen die Gruppen des Layertyps, zum Beispiel **Aggregation** für Punktlayer (Punktcluster, Punktverdrängung, Heatmap; **Keine** stellt die vorige Darstellung wieder her), die **Darstellungsart**, **Punktgröße** und der **maximale Fehler** einer Punktwolke oder die dargestellten Datensätze (**Skalar**, **Vektoren**) und das **Netzgitter** eines Netzes.

Bei Vektorlayern steht hinter **Zeichnen** die Gruppe **Symbol**: Unter **Klasse** eine Kategorie, Klasse oder Regel wählen (oder in der Layerliste auf die Klasse klicken), dann **Füllfarbe**, **Randfarbe** und **Breite** direkt ändern. Die Breite ist bei Punkten die Größe, bei Linien die Linienbreite und bei Flächen die Randbreite. Mit **Alle Kategorien** (bzw. **Alle Klassen**, **Alle Regeln**) gilt die Breite für jede Klasse; die Farben sind dann grau, weil jede Klasse ihre eigene hat. Bei einem Einzelsymbol gibt es nichts zu wählen, **Klasse** ist dann grau. **Symbol bearbeiten** öffnet den Symboleditor von QGIS für die gewählte Klasse. Jede Änderung lässt sich wie im Panel Layer-Styling rückgängig machen. Ist ein Wert über einen Ausdruck bestimmt, bleibt das Feld grau; der Tooltip nennt den Grund.

**Gruppe:** Deckkraft, Mischmodus und Sichtbarkeitsbereich gelten für die ganze Gruppe. QGIS kennt sie nur, wenn die Gruppe *als Gruppe dargestellt* wird; die erste Änderung schaltet das ein (Knopf **Als Gruppe darstellen**, ausschalten nimmt die Einstellungen der Gruppe zurück). **Exklusiv** lässt immer nur einen Layer der Gruppe sichtbar; die Layerliste zeigt dann Kreise statt Haken. **Auf Gruppe zoomen** zeigt alle ihre Layer.

**Daten** eines Vektorlayers oder einer Tabelle: Die Gruppe **Felder** legt Felder an (**Feld hinzufügen**: Name, Typ, Länge, Genauigkeit, Alias, Kommentar), **löscht** und **benennt** sie **um**; dazu der **Feldrechner**. Im Bearbeitungsmodus landet die Änderung im Bearbeitungspuffer und lässt sich rückgängig machen, sonst wird sie nach einer Rückfrage direkt in die Datenquelle geschrieben. Kann die Datenquelle keine Felder ändern, sind die Knöpfe ausgegraut. **Felder** unter Datenentwurf öffnet die Feldliste der Layereigenschaften.

**Beschriftung** eines Vektorlayers: **Beschriften** schaltet die Beschriftung ein. Ein Linienlayer bekommt dabei die Platzierung *Parallel*, weil QGIS Linien mit *Um Punkt* nicht beschriftet. Ein Layer kann mehrere **Beschriftungsklassen** haben, jede für eigene Objekte mit eigenem Text und Stil. Die Klasse wählt die Liste; die Knöpfe daneben legen eine **neue Klasse** an (Kopie der gewählten) oder **löschen** die gewählte. **Filter** legt fest, welche Objekte eine Klasse beschriftet, **Klasse beschriften** schaltet sie ein oder aus, und **Feld** wählt das Feld für den Text; sein Knopf ε öffnet den Ausdruckseditor für einen Text aus mehreren Feldern.

**Beschriftungsklassen** (erster Knopf der Gruppe) schaltet zwischen Beschriftung nach Klassen und einer einfachen Beschriftung um. Sind die Klassen an, zeigt und ändert jede Gruppe des Tabs (Sichtbarkeitsbereich, Textsymbol, Platzierung) nur die in der Liste gewählte Klasse; die Maßstabsgrenzen stehen im Maßstabsbereich der Klasse, also dort, wo auch die Regelliste der Layereigenschaften sie zeigt. Sind die Klassen aus, steuern die Gruppen die einfache Beschriftung, und die Klassenbefehle sind ausgegraut. Beim Umschalten geht nichts verloren: Die verlassene Fassung bleibt im Projekt gemerkt und kommt unverändert zurück. Beim ersten Einschalten wird die einfache Beschriftung zur Klasse *Standard*, ausgeschaltet, damit nichts doppelt beschriftet wird; **Neue Klasse** legt eine eingeschaltete Klasse an.

Befehle, die gerade nicht anwendbar sind (zum Beispiel *Auswahl aufheben* ohne Auswahl), sind ausgegraut.

## Buttons, Menüs und Galerien

- **Große, mittlere und kleine Buttons** führen einen Befehl aus. Buttons, die etwas ein- oder ausschalten (zum Beispiel ein Kartenwerkzeug), bleiben hervorgehoben, solange sie aktiv sind.
- **Split-Buttons** haben zwei Teile: Der obere oder linke Teil führt den Hauptbefehl aus, der Pfeil ▾ öffnet verwandte Befehle.
- **Menüs** (Beschriftung mit ▾) öffnen eine Liste von Befehlen. Menüs mit genau einer Wahl, wie **Einrasttyp** oder **Digitalisiertechnik** (Tab Bearbeiten), zeigen das Icon der eingestellten Wahl; es folgt auch Änderungen in QGIS selbst.
- **Galerien** zeigen eine Auswahl von Werkzeugen oder Stilen (zum Beispiel die Geoverarbeitungswerkzeuge im Tab Analyse). Der Pfeil an der Seite zeigt alle Einträge. Welche Einträge erscheinen, lässt sich ändern, siehe [Ribbon anpassen](customize.md).
- **Steuerelemente** wie Felder für Maßstab, Deckkraft oder Schrift wirken direkt auf den aktiven Layer.
- **Dialog-Launcher:** Der kleine Pfeil ↘ rechts unten in einer Gruppe öffnet den passenden QGIS-Dialog mit weiteren Einstellungen.
- **Tooltips** zeigen Name, Beschreibung und Tastenkürzel eines Befehls.

**Dropdown, Menü oder Galerie?** Alle drei haben einen Pfeil ▾, sie unterscheiden sich darin, was ein Klick auf den Button selbst macht:

| Form | Klick auf den Button | Pfeil ▾ | Gut für |
|---|---|---|---|
| **Dropdown** (Split-Button) | führt den Hauptbefehl aus | Liste weiterer Befehle | einen häufigen Befehl mit seltenen Verwandten |
| **Menü** | öffnet nur die Liste | – (der ganze Button ist der Pfeil) | mehrere gleichrangige Befehle unter einer eigenen Beschriftung |
| **Galerie** | öffnet ein Feld mit Kacheln | – | viele ähnliche Befehle, die man am Icon erkennt |

Alle drei lassen sich im Editor auch selbst aus einem Button machen, siehe [Eigene Dropdowns, Menüs und Galerien](customize.md).

Ist das Fenster schmal, klappen Gruppen von rechts zu einem einzelnen Button zusammen. Ein Klick darauf zeigt die Gruppe als Ausklappliste.

## Schnellzugriffsleiste

Die kleinen Icons links in der Kopfzeile bilden die **Schnellzugriffsleiste**. Ihre Befehle sind in jedem Tab erreichbar.

![Menü der Schnellzugriffsleiste](../images/de/quick_access_menu.png)

- **Befehl hinzufügen:** Rechtsklick auf einen Befehl im Ribbon, dann **Zur Schnellzugriffsleiste hinzufügen**.
- **Befehl entfernen:** im Menü ▾ das Häkchen entfernen, oder Rechtsklick darauf und **Aus Schnellzugriffsleiste entfernen**.
- **Reihenfolge:** im Editor, siehe [Ribbon anpassen](customize.md).
- **Standard wiederherstellen** im Menü ▾ stellt die gelieferten Befehle wieder her.

Das Menü ▾ enthält außerdem **Ribbon minimieren** und **Einstellungen …**. Das Rechtsklick-Menü des Ribbons bietet Ribbon minimieren, Ribbon anpassen (Editor), Anordnungen, Einstellungen und diese Anleitung. **Einstellungen …** öffnet die Ribbon-Einstellungen mit den Seiten Allgemein, Darstellung, Tastatur, Attributtabelle, Kartenreiter und Layout-Fenster; Seiten ohne Bezug (etwa im Layout-Fenster) sind ausgegraut:

![Rechtsklick-Menü des Ribbons](../images/de/context_menu.png)

## Ribbon minimieren

Das Ribbon lässt sich auf seine Kopfzeile verkleinern, damit die Karte mehr Platz hat:

- Knopf **^** rechts in der Kopfzeile,
- **Strg+F1** (Mac: ⌥⌘T),
- Doppelklick auf einen Tab,
- **Ribbon minimieren** im Menü ▾ oder im Rechtsklick-Menü.

![Minimiertes Ribbon](../images/de/minimized.png)

Im minimierten Zustand zeigt ein Klick auf einen Tab das Ribbon über der Karte. Ein Klick daneben schließt es wieder. Dauerhaft zeigt man es mit dem Knopf zum Anheften, mit Strg+F1 oder mit einem erneuten Doppelklick auf einen Tab. Der Zustand bleibt für den nächsten Start erhalten.

## Befehlssuche

Das Suchfeld rechts in der Kopfzeile findet Befehle nach Name oder Beschreibung, siehe [Tastatur: Kürzel und Suche](keyboard.md).
