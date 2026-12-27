"""Tests for Layers pane UI/UX improvements: duplicate, delete, visible/sidecar, locked."""

from __future__ import annotations

import os
from PIL import Image
from PyQt6.QtWidgets import QApplication, QGraphicsItem

from glorydial.formats import reader, sidecar, writer
from glorydial.model.block import Frame, Project, ProjectHeader, TextLayerConfig
from glorydial.ui.layers import COL_LOCKED, COL_VISIBLE
from glorydial.ui.main_window import MainWindow
from glorydial.ui.undo_commands import DuplicateBlockCommand


_APP = None


def _get_app():
    global _APP
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _APP = QApplication.instance()
    if _APP is None:
        _APP = QApplication([])
    return _APP


def _make_sample_project() -> Project:
    proj = Project(header=ProjectHeader(), screen_width=240, screen_height=240, compression_version=3)
    b1 = proj.add_block(1)  # Background
    b1.frames = [Frame(Image.new("RGBA", (240, 240), (10, 20, 30, 255)))]
    b2 = proj.add_block(11)  # MonthsDigits
    b2.x, b2.y = 40, 50
    b2.frames = [Frame(Image.new("RGBA", (20, 30), (255, 255, 255, 255)))]
    b3 = proj.add_block(13)  # DayDigits
    b3.x, b3.y = 100, 50
    b3.frames = [Frame(Image.new("RGBA", (20, 30), (200, 200, 200, 255)))]
    return proj


def test_hidden_layer_excluded_from_bin_and_preserved_in_sidecar(tmp_path):
    proj = _make_sample_project()
    proj.blocks[13].visible = False
    proj.blocks[11].locked = True

    bin_path = str(tmp_path / "face.bin")
    writer.write_bin(proj, bin_path, version=3)
    sidecar.save_sidecar(proj, bin_path)

    # Reading ONLY the .bin must not contain the hidden block (13)
    loaded_bin_only, report = reader.read_bin(bin_path)
    assert not report.errors
    assert 1 in loaded_bin_only.blocks
    assert 11 in loaded_bin_only.blocks
    assert 13 not in loaded_bin_only.blocks

    # Loading the sidecar restores block 13 as hidden and block 11 as locked
    assert sidecar.load_sidecar(loaded_bin_only, bin_path) is True
    assert 13 in loaded_bin_only.blocks
    assert loaded_bin_only.blocks[13].visible is False
    assert len(loaded_bin_only.blocks[13].frames) == 1
    assert loaded_bin_only.blocks[13].x == 100
    assert loaded_bin_only.blocks[11].locked is True


def test_locked_block_cannot_be_selected_moved_or_deleted():
    _get_app()
    win = MainWindow()
    win.project = _make_sample_project()
    win.project.blocks[11].locked = True
    win._refresh_all()

    # Canvas item for locked block must not be selectable or movable
    item = win.canvas._scene.items_by_block[11]
    assert not (item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
    assert not (item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable)

    # MainWindow guards move, property edit, and delete for locked block
    win._on_block_moved(11, 99, 99)
    assert (win.project.blocks[11].x, win.project.blocks[11].y) == (40, 50)

    win._on_property_changed(11, "x", 123)
    assert win.project.blocks[11].x == 40

    win._on_delete_block(11)
    assert 11 in win.project.blocks

    # Unlocking restores editability
    win._on_lock_toggled(11, False)
    assert win.project.blocks[11].locked is False
    win._on_block_moved(11, 99, 99)
    assert (win.project.blocks[11].x, win.project.blocks[11].y) == (99, 99)


def test_duplicate_block_command_and_undo():
    proj = _make_sample_project()
    src = proj.blocks[11]
    src.text_config = TextLayerConfig(enabled=True, font_size=28, frame_texts=["0", "1"])

    selected = []
    cmd = DuplicateBlockCommand(proj, src, 15, lambda tid: selected.append(tid))
    cmd.redo()

    assert 15 in proj.blocks
    cloned = proj.blocks[15]
    assert cloned.x == src.x and cloned.y == src.y
    assert len(cloned.frames) == len(src.frames)
    assert cloned.text_config is not None
    assert cloned.text_config.font_size == 28
    assert selected[-1] == 15

    cmd.undo()
    assert 15 not in proj.blocks
    assert selected[-1] == 11


def test_layers_panel_columns_buttons_and_footer():
    _get_app()
    win = MainWindow()
    win.project = _make_sample_project()
    win.project.blocks[11].locked = True
    win.project.blocks[13].visible = False
    win._refresh_all()

    lp = win.layers_panel
    assert COL_VISIBLE == 0
    assert COL_LOCKED == 1
    assert lp.footer_label.text() == "3 blocks · 1 hidden · 1 locked"
    assert not lp.duplicate_btn.isEnabled()
    assert not lp.delete_btn.isEnabled()

    # Select locked block: Duplicate enabled, Delete disabled
    lp.select_blocks([11])
    assert lp.duplicate_btn.isEnabled()
    assert not lp.delete_btn.isEnabled()

    # Select unlocked block: both enabled
    lp.select_blocks([13])
    assert lp.duplicate_btn.isEnabled()
    assert lp.delete_btn.isEnabled()


def test_main_menus_have_icons_and_flattened_align():
    _get_app()
    win = MainWindow()
    menus = {act.text().replace("&", ""): act.menu() for act in win.menuBar().actions() if act.menu() is not None}
    assert set(["File", "Edit", "Device", "View", "Help"]).issubset(menus.keys())

    # Edit menu should have Align actions directly, with no Align submenu
    edit_actions = menus["Edit"].actions()
    submenus = [a.text().replace("&", "") for a in edit_actions if a.menu() is not None]
    assert "Align" not in submenus
    edit_texts = [a.text().replace("&", "") for a in edit_actions if not a.isSeparator()]
    for expected in (
        "Align Left",
        "Align Center Horizontally",
        "Align Right",
        "Align Top",
        "Align Middle Vertically",
        "Align Bottom",
    ):
        assert expected in edit_texts

    # Every non-separator, non-checkable action in the 5 menus should have an icon
    for menu_name in ("File", "Edit", "Device", "View", "Help"):
        for action in menus[menu_name].actions():
            if action.isSeparator() or action.isCheckable():
                continue
            assert not action.icon().isNull(), f"{menu_name} -> {action.text()} is missing an icon"


def test_layers_context_menu_icons_and_canvas_header():
    _get_app()
    win = MainWindow()
    win.project = _make_sample_project()
    win._refresh_all()

    lp = win.layers_panel
    lp.select_blocks([11])
    menu, _ = lp._build_context_menu(show_header=False)
    assert menu is not None
    non_sep = [a for a in menu.actions() if not a.isSeparator()]
    assert len(non_sep) > 0
    for action in non_sep:
        assert not action.icon().isNull(), f"Layers context menu action '{action.text()}' is missing an icon"

    # With header (canvas right-click) - single selection
    menu_hdr, _ = lp._build_context_menu(show_header=True)
    assert menu_hdr is not None
    first = menu_hdr.actions()[0]
    assert not first.isEnabled()
    assert first.text() == win.project.blocks[11].name

    # With header (canvas right-click) - multi selection
    lp.select_blocks([11, 13])
    menu_multi, _ = lp._build_context_menu(show_header=True)
    assert menu_multi is not None
    first_multi = menu_multi.actions()[0]
    assert not first_multi.isEnabled()
    assert win.project.blocks[11].name in first_multi.text()
    assert win.project.blocks[13].name in first_multi.text()


def test_canvas_right_click_selects_and_requests_context_menu():
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QContextMenuEvent

    _get_app()
    win = MainWindow()
    win.project = _make_sample_project()
    win._refresh_all()

    item = win.canvas._scene.items_by_block[11]
    scene_pt = item.sceneBoundingRect().center()
    view_pt = win.canvas.mapFromScene(scene_pt)
    received = []
    win.canvas.context_menu_requested.disconnect(win._on_canvas_context_menu)
    win.canvas.context_menu_requested.connect(lambda pt: received.append(pt))

    ev = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, view_pt, win.canvas.mapToGlobal(view_pt))
    win.canvas.contextMenuEvent(ev)

    assert len(received) == 1
    assert 11 in win.canvas._scene.selected_type_ids()
