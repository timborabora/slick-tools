# Slick Addons

Meine Blender-Addons für einen schnelleren Workflow. Getestet mit Blender 5.3, läuft ab 4.2.

| Addon | Was es macht |
|---|---|
| [Slick Export](addons/slick_export) | Exportiert jedes ausgewählte Asset als eigene Datei auf 0,0,0, mit deinen Export-Presets |

## Auf einer Workstation einrichten

Einmal pro Rechner:

1. Blender öffnen, **Edit › Preferences › Get Extensions**.
2. Oben rechts im Dropdown **Repositories › + › Add Remote Repository**.
3. Als URL eintragen:
   ```
   https://github.com/timborabora/slick-tools/releases/download/extensions/index.json
   ```
4. **Check for Updates on Startup** anhaken.
5. Danach tauchen die Slick-Addons in der Liste auf und lassen sich mit einem Klick installieren.

Neue Versionen meldet Blender ab dann beim Start von selbst.

## Neue Version veröffentlichen

1. Code ändern.
2. In der `blender_manifest.toml` des Addons die `version` hochzählen, z. B. `1.0.0` → `1.0.1`.
3. Auf `main` pushen.

GitHub testet das Addon in Blender 5.3, baut die ZIP, legt ein Release an und aktualisiert die `index.json`. Ohne neue Versionsnummer wird nur getestet.

## Presets auf allen Rechnern

Export-Presets speichert Blender pro Rechner. Damit sie überall gleich sind, gibt es zwei Wege:

- **Mit dem Addon ausliefern:** Preset-Dateien nach `addons/slick_export/presets/<operator>/` kopieren, also z. B. `presets/export_scene.fbx/Unreal.py`. Version hochzählen, pushen, fertig.
- **Geteilter Ordner:** In den Addon-Einstellungen unter *Shared preset folder* einen Ordner angeben, der ohnehin synchronisiert wird. Presets von dort haben Vorrang vor lokalen.

Deine vorhandenen Presets liegen hier:

- Windows: `%APPDATA%\Blender Foundation\Blender\5.3\scripts\presets\operator\`
- Linux: `~/.config/blender/5.3/scripts/presets/operator/`
- macOS: `~/Library/Application Support/Blender/5.3/scripts/presets/operator/`

## Entwicklung

Tests laufen ohne Blender-Oberfläche:

```
pip install -r requirements-test.txt
python tests/test_slick_export.py
```

ZIP und Index lokal bauen:

```
python tools/build.py zips
python tools/build.py index --base-url https://github.com/timborabora/slick-tools/releases/download
```

Lizenz: GPL-3.0-or-later, wie Blender selbst.
