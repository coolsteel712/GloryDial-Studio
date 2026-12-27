"""Unit/UI tests for Undo/Redo, dirty tracking, zoom/pan, and selection sync."""

import os

import pytest

QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

from PyQt6.QtWidgets import QApplication

from glorydial.formats import reader

SAMPLE = os.path.join(os.path.dirname(__file__), "Double Circle.bin")

_app = None


def _get_app():
    global _app
    if _app is None:
        _app = QApplication.instance() or QApplication([])
    return _app


def _make_window():
    _get_app()
    from glorydial.ui.main_window import MainWindow

    win = MainWindow()
    project, _ = reader.read_bin(SAMPLE)
    win.project = project
    win.current_path = SAMPLE
    win.undo_stack.clear()
    win.undo_stack.setClean()
    win._refresh_all()
    win._update_window_title()
    return win


def test_undo_redo_move_block():
    win = _make_window()
    orig = (win.project.blocks[1].x, win.project.blocks[1].y)
    win._on_block_moved(1, orig[0] + 10, orig[1] + 5)
    assert (win.project.blocks[1].x, win.project.blocks[1].y) == (orig[0] + 10, orig[1] + 5)
    assert not win.undo_stack.isClean()
    assert win.windowTitle().endswith("*")

    win.undo_stack.undo()
    assert (win.project.blocks[1].x, win.project.blocks[1].y) == orig
    assert win.undo_stack.isClean()
    assert not win.windowTitle().endswith("*")

    win.undo_stack.redo()
    assert (win.project.blocks[1].x, win.project.blocks[1].y) == (orig[0] + 10, orig[1] + 5)


def test_undo_redo_property_and_visibility():
    win = _make_window()
    orig_speed = win.project.blocks[1].animation_speed
    win._on_property_changed(1, "animation_speed", orig_speed + 7)
    assert win.project.blocks[1].animation_speed == orig_speed + 7
    win.undo_stack.undo()
    assert win.project.blocks[1].animation_speed == orig_speed

    orig_vis = win.project.blocks[1].visible
    win._on_visibility_toggled(1, not orig_vis)
    assert win.project.blocks[1].visible is (not orig_vis)
    win.undo_stack.undo()
    assert win.project.blocks[1].visible is orig_vis


def test_undo_redo_delete_block():
    win = _make_window()
    assert 1 in win.project.blocks
    win._on_delete_block(1)
    assert 1 not in win.project.blocks
    win.undo_stack.undo()
    assert 1 in win.project.blocks
    win.undo_stack.redo()
    assert 1 not in win.project.blocks


def test_layers_selection_syncs_to_canvas():
    win = _make_window()
    win._on_layers_selected(1)
    assert win.canvas._scene.selected_type_id() == 1


def test_canvas_zoom_and_fit():
    win = _make_window()
    assert win.canvas._fit_mode is True
    win.canvas.zoom_in()
    assert win.canvas._fit_mode is False
    assert win.canvas._zoom_factor > 1.0
    win.canvas.zoom_out()
    assert abs(win.canvas._zoom_factor - 1.0) < 1e-6
    win.canvas.reset_zoom()
    assert win.canvas._fit_mode is False
    assert win.canvas._zoom_factor == 1.0
    win.canvas.fit_to_view()
    assert win.canvas._fit_mode is True


def test_save_clears_dirty_flag(tmp_path):
    win = _make_window()
    win._on_block_moved(1, 50, 60)
    assert not win.undo_stack.isClean()
    out = str(tmp_path / "saved.bin")
    win._write_to(out)
    assert win.undo_stack.isClean()
    assert not win.windowTitle().endswith("*")


def test_animation_speed_to_fps_calibration():
    from glorydial.rendering.simulation import animation_speed_to_fps

    assert animation_speed_to_fps(0) == 0.0
    assert animation_speed_to_fps(-5) == 0.0
    assert abs(animation_speed_to_fps(1) - 1.0) < 1e-6
    assert abs(animation_speed_to_fps(100) - 8.0) < 1e-6
    assert 1.0 < animation_speed_to_fps(50) < 8.0
    assert abs(animation_speed_to_fps(200) - 16.0) < 1e-6


def test_frames_reorder_and_multi_delete_undo_redo():
    win = _make_window()
    # Pick a block with multiple frames
    multi_id = next(tid for tid, b in win.project.blocks.items() if len(b.frames) >= 4)
    win._on_layers_selected([multi_id])
    orig_frames = list(win.project.blocks[multi_id].frames)

    # Reorder frame 0 to after index 2 (target=3)
    win._on_frames_reorder([0], 3)
    assert win.project.blocks[multi_id].frames[2] is orig_frames[0]
    win.undo_stack.undo()
    assert win.project.blocks[multi_id].frames == orig_frames

    # Multi-delete frames 0 and 2
    win._on_frames_delete([0, 2])
    assert len(win.project.blocks[multi_id].frames) == len(orig_frames) - 2
    assert win.project.blocks[multi_id].frames[0] is orig_frames[1]
    win.undo_stack.undo()
    assert win.project.blocks[multi_id].frames == orig_frames


def test_frame_selection_preview_and_layer_playback():
    from glorydial.rendering.simulation import resolve_frame_index

    win = _make_window()
    multi_id = next(tid for tid, b in win.project.blocks.items() if len(b.frames) >= 3)
    block = win.project.blocks[multi_id]
    win._on_layers_selected([multi_id])

    # Not in live mode: selecting frame 2 overrides preview frame
    assert not win.simulation_panel.state.is_live
    win._on_frame_selected(2)
    assert resolve_frame_index(block, win.simulation_panel.state) == 2

    # Play button starts per-layer preview timer and advances frames
    win._on_frame_play_toggled(True)
    assert win._layer_play_timer.isActive()
    before = win.simulation_panel.state.frame_overrides[multi_id]
    win._tick_layer_preview()
    after = win.simulation_panel.state.frame_overrides[multi_id]
    assert after == (before + 1) % len(block.frames)

    win._on_frame_play_toggled(False)
    assert not win._layer_play_timer.isActive()


def test_bidirectional_multi_selection_sync():
    win = _make_window()
    ids = [tid for tid in win.canvas._scene.items_by_block.keys()][:2]
    assert len(ids) == 2

    # Layers -> Canvas
    win._on_layers_selected(ids)
    assert set(win.canvas._scene.selected_type_ids()) == set(ids)

    # Canvas -> Layers
    win.canvas._scene.clearSelection()
    for tid in ids:
        win.canvas._scene.items_by_block[tid].setSelected(True)
    assert set(win.layers_panel.selected_type_ids()) == set(ids)


def test_multi_layer_batch_move_property_delete_and_align():
    win = _make_window()
    movable_ids = [
        tid for tid, b in win.project.blocks.items()
        if tid != 0 and tid in win.canvas._scene.items_by_block
    ][:2]
    assert len(movable_ids) == 2
    b0, b1 = win.project.blocks[movable_ids[0]], win.project.blocks[movable_ids[1]]
    orig0, orig1 = (b0.x, b0.y), (b1.x, b1.y)

    # Batch move + undo
    win._on_blocks_moved([(movable_ids[0], orig0[0] + 10, orig0[1] + 5), (movable_ids[1], orig1[0] + 10, orig1[1] + 5)])
    assert (b0.x, b0.y) == (orig0[0] + 10, orig0[1] + 5)
    assert (b1.x, b1.y) == (orig1[0] + 10, orig1[1] + 5)
    win.undo_stack.undo()
    assert (b0.x, b0.y) == orig0 and (b1.x, b1.y) == orig1

    # Batch property change + undo
    win._on_properties_changed(movable_ids, "animation_speed", 42)
    assert b0.animation_speed == 42 and b1.animation_speed == 42
    win.undo_stack.undo()

    # Align left
    win._on_layers_selected(movable_ids)
    win._align_selected("left")
    assert b0.x == b1.x

    # Batch delete + undo
    win._on_delete_blocks(movable_ids)
    assert movable_ids[0] not in win.project.blocks
    assert movable_ids[1] not in win.project.blocks
    win.undo_stack.undo()
    assert movable_ids[0] in win.project.blocks
    assert movable_ids[1] in win.project.blocks
