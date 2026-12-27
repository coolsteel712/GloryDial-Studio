# GloryDial Studio — Editor Guide

Detailed reference for editor behavior, panels, font/text rendering, file persistence, and keyboard shortcuts.

---

## Keyboard Shortcuts

### File & Window

| Shortcut | Action |
| :--- | :--- |
| `Ctrl+Shift+E` | Export Preview as PNG (and update the `Preview` block) |
| `Ctrl+W` | Close current watch face |
| `Ctrl+Q` | Exit application |

### Canvas

| Shortcut / Input | Action |
| :--- | :--- |
| `Ctrl+1` | Fit Canvas |
| `Ctrl+Wheel` | Zoom in/out anchored under the mouse |
| Middle-mouse drag | Pan canvas |
| Drag marquee | Multi-select blocks (`RubberBandDrag`) |
| Arrow keys | Nudge selected blocks together |
| `Ctrl+A` | Select all blocks |
| `Escape` | Clear selection |
| `Delete` | Delete selected blocks |

### Layers Panel (when focused)

| Shortcut | Action |
| :--- | :--- |
| `Ctrl+Click` / `Shift+Click` / `Ctrl+A` | Multi-select layers |
| `Ctrl+D` | Duplicate selected block |
| `V` | Toggle layer visibility |
| `L` | Toggle layer lock |
| `Delete` | Delete selected unlocked layers |

---

## Canvas, Selection & Alignment

### Zoom, Pan & Selection
* Use **View → Zoom In / Zoom Out / Actual Size (100%) / Fit Canvas (`Ctrl+1`)**, `Ctrl+Wheel` zoom anchored under the mouse, and middle-mouse drag panning over a checkerboard transparency background.
* Drag a marquee (`RubberBandDrag`) to multi-select blocks.
* Right-click a block to select it (preserving multi-selection if already selected) and open the shared **Layers** context menu with the selected item name(s) shown at the top.
* Drag or use arrow keys to nudge selected blocks together, press `Delete` to remove selected blocks, `Ctrl+A` to select all, or `Escape` to clear the selection.

### Selection Sync, Alignment & Status Bar
* Multi-selection syncs bidirectionally in-place between **Layers** and the canvas without rebuilding the layers tree.
* Align selected layers from the **Edit** menu (**Left**, **Center H**, **Right**, **Top**, **Middle V**, **Bottom**) or the **Align** icon buttons inside **Properties → Position & Timing**.
* Use the **Align to** radio buttons (**Canvas**, **Selection**, **Key layer**) to control how 2+ selected layers align:
  * When only 1 layer is selected, **Canvas** is auto-selected and **Selection** / **Key layer** are disabled.
  * **Key layer** aligns to the first selected non-background layer.
* The status bar displays the active selection (`x, y, w×h` for one block, or `N blocks selected` for multiple).

---

## Layers Panel

### Stack Order & Preview Layer
* Ordered front-to-back to match the canvas stack:
  1. `Preview` at the very top
  2. Hands descending by ID
  3. Non-hands descending by ID
  4. `Background` at the bottom
* `Preview` starts hidden (`visible = False`) when opened or added, can be toggled visible to overlay on top of the canvas, and is always included when compiling to `.bin`.

### Columns, Icons & Summary
* Narrow leftmost **Visible** (eye icon) and **Locked** (lock icon) toggle columns.
* 16×16 thumbnails (respecting `Digit '0'` frame offset on compound multi-digit blocks) or color-coded category placeholder icons:
  * 7-segment `88` — multi-digit
  * `8` — single-digit
  * `T` — text/delimiters
  * Filmstrip — `Animation`
  * Clock — hands
  * Image placeholder — graphics
  * Color swatch — frameless `Background`
* Matching category-colored block names (or the selected font color when **Use font rendering** is enabled).
* Compact right-aligned `ID` and `Frames` columns.
* Footer summary: `N blocks · X hidden · Y locked`.

### Actions, Multi-Selection & Locking
* Icon action buttons for:
  * **Add Block** (whose dialog shares the same category icons and colors)
  * **Duplicate** (clones frames, properties, and text settings into a chosen unused block type, undoable)
  * **Delete**
* Supports multi-selection (`Ctrl+Click`, `Shift+Click`, `Ctrl+A`) for batch visibility/lock toggling, deletion, and editing shared properties in **Properties**.
* **Locked layers** cannot be selected, dragged, nudged, aligned, edited, or deleted until unlocked.
* **Hidden layers** are dimmed/italicized, excluded from the compiled `.bin` (except `Preview`), and preserved in the sidecar `.json`.
* Right-click context menu supports: **Duplicate block...**, **Duplicate frames from...**, **Solo (hide others)**, **Show / Hide**, **Lock / Unlock**, **Show All**, **Hide All**, **Unlock All**, and **Delete**.

---

## Frames Panel

* Drag and drop frame thumbnails horizontally to reorder frames (with visual drop indicator, text-frame sync, and Undo/Redo).
* Supports multi-selection (`Ctrl+Click`, `Shift+Click`, `Ctrl+A`) for batch **Delete** and **Duplicate** (from another block, undoable).
* Selecting a frame previews it on the canvas when not in live mode; use the **▶ Play** / **■ Stop** button to preview the selected layer's animation at its calibrated speed.
* Buttons are automatically enabled/disabled based on whether a block or frame is selected, and all buttons include tooltips.
* When **Use font rendering** is enabled on a layer, a text field appears directly under each frame thumbnail so you can customize the rendered text per frame, and selecting one or more frames lets you override **Size** and **Color** for just those frames in **Properties**.

---

## Font / Text Layers

Non-graphic layers (all `*Digits` blocks, `MonthsNames`, `DaysOfWeek`, `AmPmText`, `CelsiusFahrenheitText`, `KmMiText`, delimiters, `BpmText`, `StepsText`, `CaloriesText`, and `Percent`) can be rendered from a font instead of imported images via the **Font / Text layer** section in **Properties**.

### Layout & Controls
Controls are grouped side by side for a compact layout:
* **Source** (`System` / `Folder`) with **Anti-aliasing** (default on; uncheck for crisp pixel fonts)
* **Font** (with an icon-based **Rescan current .bin folder for fonts** button in Folder mode)
* **Size** with **Color**
* **Background** (`Transparent` / `#RRGGBB`, with a clear `×` button)
* **Auto size** with **Fit to glyph pixels** (ignore line height)
* **Align** icon buttons for horizontal (`Left`, `Center`, `Right`, `Justified`) and vertical (`Top`, `Middle`, `Bottom`) alignment, defaulting to `Center` / `Middle`
* **Frame** (`W` / `H`)

### Sizing, Transparency & Defaults
* Setting a solid **Background** color fills frames opaquely (in both normal and `tight_bounds` modes) and automatically unchecks **Black is transparent**; clearing it back to transparent automatically re-checks **Black is transparent** (with full undo/redo support).
* All frames in a layer share a single uniform size:
  * When **Auto size** is enabled, frames are padded to the widest and tallest text in that layer so digits and labels align evenly, and **W / H** are disabled while displaying the actual calculated dimensions.
  * Unticking **Auto size** restores the previously stored manual values.
* Enabling **Fit to glyph pixels (ignore line height)** crops each rendered glyph to its actual non-empty pixel bounds instead of using the font's full line height before aligning it inside the auto or manual frame dimensions.
* The last used font source, font, size, color, anti-aliasing, tight-bounds, and alignment settings are remembered and pre-filled when switching to another text-capable layer that does not yet have font settings configured.
* **Per-frame color & size overrides:** With one or more frames selected in the **Frames** panel, **Size** and **Color** in **Properties** show and edit those selected frames' overrides (with mixed-value indication when selected frames differ, undoable/redoable). Deselecting all frames returns **Properties** to editing the layer defaults while preserving existing per-frame overrides.

### V1 / V2 Compilation Behavior
* When compiling to **V1/V2** (RGB565 without alpha):
  * Transparent text layers (`bg_color` unset) are automatically composited onto an opaque black background and exported with **Black is transparent** enabled.
  * Text layers with a solid **Background** color preserve `black_is_transparent = False` and opaque black text on the colored background.

---

## Special Layer Properties

### Background Color (Frameless Background Layer)
* When the `Background` layer has no frames, the **Appearance** section in **Properties** shows a **Background color** picker (with a clear `×` button) that fills the preview canvas and PNG export at `screen_width × screen_height`.
* Compiling to `.bin` synthesizes a 1-frame solid-color image so the watch displays the color, while the sidecar `.json` persists `background_color` with `frames = []` so it remains color-editable on reload.

### Weekday Frames (Preview Only)
* When `DaysOfWeek` is selected, **Properties** shows a **Weekday frames (preview only)** section with **Monday is at frame** (`0–6`, default `1` for Sunday-first `SUN..SAT` frame orders).
* This setting is undoable/redoable, preserved when duplicating a block, and persisted in the sidecar `.json` (including hidden blocks) without affecting `.bin` output.

---

## Simulation Panel

* The **Battery** slider displays a live percentage readout next to the slider.
* When **Use system time (live)** is checked and the `Background` layer has multiple frames with **Animation Speed** `> 0`, the background animates using the calibrated speed:
  * `1 → 1 FPS`
  * `100 → 8 FPS` (linearly interpolated for `1–100`)
  * `0.08 × speed` for `>100` (e.g. `200 → 16 FPS`)

---

## Files, Persistence & Export

### Undo / Redo
* Full `QUndoStack` support via the **Edit** menu (`Undo` / `Redo`) covering:
  * Block moves (single and multi-block, merging rapid nudges)
  * Property edits (single and batch)
  * Visibility toggles
  * Block additions/deletions (single and batch)
  * Font/text configuration changes (`SetTextConfigCommand`)
  * Frame replacements/reordering

### Unsaved-Changes Tracking
* Window title shows the active filename and dirty marker (`GloryDial Studio — <filename|Untitled>[*]`), with discard confirmation on **New**, **Open**, **Close** (`Ctrl+W`), drag-and-drop open, and window close / **Exit** (`Ctrl+Q`).

### Drag-and-Drop Import
* Drop `.bin` files onto the main window to open them.
* Drop images (`.png`, `.bmp`, `.jpg`, `.jpeg`, `.gif`) onto the **Frames** panel to import frames.

### Save / Save As & Sidecar `.json`
* If the chosen filename has no extension when saving a watch face (**Save** / **Save As**), `.bin` is appended automatically, and write errors are shown in a dialog instead of crashing.
* Saving writes both `<name>.bin` (rendered raster frames for visible layers) and `<name>.json` alongside it. The sidecar `.json` persists:
  * Font/text layer settings, per-frame text, and per-frame color/size overrides
  * Frameless `Background` color
  * `weekday_monday_frame`
  * Hidden layers excluded from `.bin`
  * Locked layer state
* Opening a `.bin` automatically loads its matching `.json` sidecar if present.

### Export Preview as PNG
* **File → Export Preview as PNG...** (`Ctrl+Shift+E`) exports all visible canvas layers (excluding `Preview`) and automatically replaces the `Preview` block's frame with the exported image (undoable/redoable).
* If the chosen filename has no extension, `.png` is appended automatically, and save errors are shown in a dialog instead of crashing.

---

## Workspace & Device Manager

* **Toolbar shortcuts & tooltips:** Toolbar actions (**New**, **Open**, **Save**, **Add Block**, **Devices**) include tooltips and keyboard shortcuts.
* **Dock toggles & layout persistence:** Toggle any dock panel (**Layers**, **Properties**, **Simulation**, **Frames**) from the **View** menu. Window geometry, dock/toolbar state, and last open directory are saved across sessions.
* **Stable dock panels:** All dock panels (**Layers**, **Properties**, **Simulation**, and **Frames**) are wrapped in scrollable containers (`QScrollArea`) so switching between blocks does not resize the main preview canvas.
* **Device Manager:** Selecting a device in **Device → Device Manager...** and clicking **OK** applies its name and screen dimensions (`width` × `height`) to the current project and refreshes the canvas.
