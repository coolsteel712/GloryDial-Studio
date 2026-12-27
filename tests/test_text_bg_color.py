"""Tests for solid background color on text layers and BlackIsTransparent auto-toggle."""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from glorydial.formats.reader import read_bin
from glorydial.formats.sidecar import load_sidecar, save_sidecar
from glorydial.formats.writer import compile_bin, write_bin
from glorydial.model.block import Block, Project, ProjectHeader, TextLayerConfig
from glorydial.rendering.text_frames import render_text_frames
from glorydial.ui.main_window import MainWindow


_APP = None


def _app() -> QApplication:
    global _APP
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    _APP = app
    return app


def test_render_text_frames_solid_bg_with_black_text():
    _app()
    for tight in (False, True):
        cfg = TextLayerConfig(
            enabled=True,
            font_size=24,
            color="#000000",
            bg_color="#FFFF00",
            antialias=False,
            auto_size=False,
            tight_bounds=tight,
            width=40,
            height=40,
            frame_texts=["8"],
        )
        frames = render_text_frames(cfg, opaque_black_bg=True)
        assert len(frames) == 1
        img = frames[0].image
        # Corner pixel must be opaque yellow background
        assert img.getpixel((0, 0)) == (255, 255, 0, 255)
        # Must contain opaque black text pixels
        pixels = list(getattr(img, "get_flattened_data", img.getdata)())
        assert (0, 0, 0, 255) in pixels
        # Every pixel must be fully opaque
        assert all(p[3] == 255 for p in pixels)


def test_writer_v1_preserves_black_is_transparent_false_for_colored_bg_text(tmp_path):
    _app()
    cfg = TextLayerConfig(
        enabled=True,
        font_size=24,
        color="#000000",
        bg_color="#FFFFFF",
        antialias=False,
        auto_size=False,
        width=32,
        height=32,
        frame_texts=["0"],
    )
    proj = Project(screen_width=240, screen_height=240, compression_version=1)
    blk = Block(
        type_id=10,
        black_is_transparent=False,
        frames=render_text_frames(cfg),
        text_config=cfg,
    )
    proj.blocks[10] = blk

    bin_path = str(tmp_path / "colored_text.bin")
    write_bin(proj, bin_path, version=1)
    save_sidecar(proj, bin_path)

    loaded, _report = read_bin(bin_path)
    assert loaded.blocks[10].black_is_transparent is False
    assert loaded.blocks[10].frames[0].image.getpixel((0, 0))[:3] == (255, 255, 255)

    assert load_sidecar(loaded, bin_path) is True
    assert loaded.blocks[10].text_config is not None
    assert loaded.blocks[10].text_config.bg_color == "#FFFFFF"
    assert loaded.blocks[10].black_is_transparent is False


def test_main_window_auto_toggles_black_is_transparent_on_bg_color():
    _app()
    win = MainWindow()
    try:
        proj = Project(screen_width=240, screen_height=240, compression_version=1)
        cfg_transparent = TextLayerConfig(
            enabled=True,
            font_size=24,
            color="#FFFFFF",
            bg_color=None,
            frame_texts=["0"],
        )
        blk = Block(
            type_id=13,
            black_is_transparent=True,
            frames=render_text_frames(cfg_transparent, opaque_black_bg=True),
            text_config=cfg_transparent,
        )
        proj.blocks[13] = blk
        win.project = proj

        # Setting a background color should auto-uncheck black_is_transparent
        cfg_colored = cfg_transparent.copy()
        cfg_colored.color = "#000000"
        cfg_colored.bg_color = "#00FF00"
        change = win._build_text_change_tuple(blk, cfg_colored)
        assert change[7] is False  # new_bit

        # Apply it and clear bg_color -> should auto-recheck black_is_transparent
        blk.text_config = cfg_colored
        blk.black_is_transparent = False
        cfg_cleared = cfg_colored.copy()
        cfg_cleared.bg_color = None
        change2 = win._build_text_change_tuple(blk, cfg_cleared)
        assert change2[7] is True  # new_bit
    finally:
        win.close()
