# Slick Export

Exportiert jedes ausgewählte Asset als eigene Datei. Vor dem Export wird es auf 0,0,0 geschoben, danach wieder zurück. An der Szene ändert sich nichts.

Zu finden im 3D-Viewport: Seitenleiste (`N`) › Tab **Slick**.

## Einstellungen

| Feld | Bedeutung |
|---|---|
| Format | FBX, glTF, OBJ, USD, STL, PLY oder Alembic |
| Preset | Deine Blender-Export-Presets für dieses Format. *Exporter defaults* nimmt Blenders Standardwerte |
| Folder | Zielordner. `//export/` liegt neben der .blend und funktioniert so auf jedem Rechner |
| File name | Vorlage für den Dateinamen. Platzhalter: `{name}`, `{collection}`, `{blend}`. Beispiel: `SM_{name}` |
| Group | **Hierarchy:** oberster Parent mit allen Children = 1 Datei. **Objects:** jedes Objekt einzeln. **Collection:** jede Collection = 1 Datei |
| Pivot | **Object origin:** der Origin landet auf 0,0,0. **Bottom center:** die Unterseite der Bounding Box landet mittig auf 0,0,0, praktisch für Props. **Keep position:** keine Verschiebung |
| Only changed | Überspringt Assets, die sich seit dem letzten Export nicht geändert haben |
| Expand to top parent | Ist nur ein Child ausgewählt, wird trotzdem die ganze Hierarchie exportiert |
| Include hidden children | Exportiert auch ausgeblendete Children mit, z. B. `UCX_`-Collision |

**Re-Export** exportiert dieselben Objekte wie beim letzten Klick auf *Export*, egal was gerade ausgewählt ist. Die Liste wird in der .blend gespeichert.

## So funktioniert „Only changed“

Für jedes Asset bildet Slick Export einen Fingerabdruck aus der fertigen Geometrie (inklusive Modifier), den UVs und Attributen, den Materialnamen, Bones, Keyframes und den Exporteinstellungen. Er landet in `slick_manifest.json` im Exportordner.

Ändert sich etwas davon, wird neu exportiert. Fehlt die Datei im Ordner, ebenfalls. Nur die Position des Roots zählt nicht, weil sie beim Export ohnehin auf 0,0,0 gesetzt wird.

Falls du sicher alles neu haben willst: Haken bei *Only changed* raus.

## Gut zu wissen

- Presets werden gelesen, aber nie als Code ausgeführt. Dateipfad und „Nur Auswahl“ setzt Slick Export immer selbst.
- Ist die Position eines Roots animiert, wird das Asset an seiner Stelle exportiert, mit Hinweis im Report.
- Objekte in ausgeschlossenen Collections können nicht exportiert werden und werden im Report genannt.
