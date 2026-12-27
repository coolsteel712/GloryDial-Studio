"""Tests for folder/zip font discovery, toggle switch UI, and sidecar persistence."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import zipfile

import numpy as np
from PIL import Image
import pytest
from PyQt6.QtWidgets import QApplication

from glorydial.formats import reader, sidecar, writer
from glorydial.model.block import Block, Frame, Project, TextLayerConfig
from glorydial.rendering.text_frames import (
    FolderFontEntry,
    FolderFontManager,
    _iter_folder_files_one_level,
    render_text_frames,
)
from glorydial.ui.properties import PropertiesPanel


_APP: QApplication | None = None


def _get_app() -> QApplication:
    global _APP
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        _APP = QApplication([])
        app = _APP
    return app


def _find_any_system_ttf() -> Path | None:
    for root in (Path("/usr/share/fonts"), Path("/usr/local/share/fonts")):
        if root.is_dir():
            for p in root.rglob("*.ttf"):
                if p.is_file():
                    return p
    return None


def test_iter_folder_files_one_level(tmp_path: Path):
    (tmp_path / "root.ttf").write_bytes(b"a")
    (tmp_path / ".hidden.ttf").write_bytes(b"b")
    sub1 = tmp_path / "sub1"
    sub1.mkdir()
    (sub1 / "one_deep.otf").write_bytes(b"c")
    sub2 = sub1 / "sub2"
    sub2.mkdir()
    (sub2 / "two_deep.ttf").write_bytes(b"d")

    found = {p.relative_to(tmp_path).as_posix() for p in _iter_folder_files_one_level(tmp_path)}
    assert found == {"root.ttf", "sub1/one_deep.otf"}


def test_folder_font_manager_loads_root_subfolder_and_zip(tmp_path: Path):
    _get_app()
    sample_ttf = _find_any_system_ttf()
    if sample_ttf is None:
        pytest.skip("No system .ttf font available for loading test")

    shutil.copy2(sample_ttf, tmp_path / "top.ttf")

    sub = tmp_path / "fonts"
    sub.mkdir()
    shutil.copy2(sample_ttf, sub / "nested.ttf")

    deep = sub / "too_deep"
    deep.mkdir()
    shutil.copy2(sample_ttf, deep / "ignored.ttf")

    zip_path = tmp_path / "pack.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.write(sample_ttf, arcname="inside/packed.ttf")
        zf.writestr("__MACOSX/._junk.ttf", b"not a font")

    mgr = FolderFontManager()
    try:
        entries = mgr.load_folder(tmp_path)
        labels = {e.source_label for e in entries}
        assert "top.ttf" in labels
        assert "fonts/nested.ttf" in labels
        assert "pack.zip::inside/packed.ttf" in labels
        assert all("too_deep" not in lbl for lbl in labels)
        assert all("__MACOSX" not in lbl for lbl in labels)
    finally:
        mgr.unload()


def test_properties_panel_font_source_toggle_and_sidecar_roundtrip(tmp_path: Path):
    _get_app()
    panel = PropertiesPanel()
    entries = [FolderFontEntry(family="TestFamily", source_label="pack.zip::Test.ttf")]
    panel.set_folder_fonts(entries, has_folder=True)

    block = Block(type_id=10)  # HoursDigits
    panel.show_block(block)

    emitted: list[TextLayerConfig] = []
    panel.text_config_changed.connect(lambda _tid, cfg: emitted.append(cfg))

    panel.text_enabled_check.setChecked(True)
    panel.text_source_switch.setChecked(True)

    assert emitted
    last = emitted[-1]
    assert last.font_source == "folder"
    assert last.font_file == "pack.zip::Test.ttf"
    assert last.font_family == "TestFamily"

    # Sidecar round-trip
    project = Project()
    project.blocks[10] = Block(type_id=10, text_config=last)
    bin_path = str(tmp_path / "face.bin")
    sidecar.save_sidecar(project, bin_path)

    loaded_project = Project()
    loaded_project.blocks[10] = Block(type_id=10)
    assert sidecar.load_sidecar(loaded_project, bin_path) is True
    loaded_cfg = loaded_project.blocks[10].text_config
    assert loaded_cfg is not None
    assert loaded_cfg.font_source == "folder"
    assert loaded_cfg.font_file == "pack.zip::Test.ttf"
    assert loaded_cfg.font_family == "TestFamily"
    assert loaded_cfg.antialias is True


def test_render_text_frames_no_antialias_binary_alpha():
    _get_app()
    cfg = TextLayerConfig(
        enabled=True,
        font_family="Sans Serif",
        font_size=14,
        color="#FFFFFF",
        antialias=False,
        auto_size=True,
        frame_texts=["0", "8"],
    )
    frames = render_text_frames(cfg)
    assert len(frames) == 2
    for frame in frames:
        alpha = np.asarray(frame.image.convert("RGBA"))[:, :, 3]
        unique_alphas = set(np.unique(alpha).tolist())
        assert unique_alphas.issubset({0, 255})


def test_properties_panel_antialias_toggle_and_sidecar_roundtrip(tmp_path: Path):
    _get_app()
    panel = PropertiesPanel()
    block = Block(type_id=10)
    panel.show_block(block)

    emitted: list[TextLayerConfig] = []
    panel.text_config_changed.connect(lambda _tid, cfg: emitted.append(cfg))

    panel.text_enabled_check.setChecked(True)
    assert panel.text_antialias_check.isChecked() is True
    panel.text_antialias_check.setChecked(False)

    assert emitted
    last = emitted[-1]
    assert last.antialias is False

    project = Project()
    project.blocks[10] = Block(type_id=10, text_config=last)
    bin_path = str(tmp_path / "face_aa.bin")
    sidecar.save_sidecar(project, bin_path)

    loaded_project = Project()
    loaded_project.blocks[10] = Block(type_id=10)
    assert sidecar.load_sidecar(loaded_project, bin_path) is True
    loaded_cfg = loaded_project.blocks[10].text_config
    assert loaded_cfg is not None
    assert loaded_cfg.antialias is False


@pytest.mark.parametrize("version", [1, 2])
def test_v1_v2_text_layer_composites_on_black_and_sets_black_is_transparent(version: int, tmp_path: Path):
    # Create an RGBA frame with transparent white (255, 255, 255, 0) and opaque white (255, 255, 255, 255)
    img = Image.new("RGBA", (4, 4), (255, 255, 255, 0))
    img.putpixel((1, 1), (255, 255, 255, 255))

    project = Project(screen_width=100, screen_height=100, compression_version=version)
    blk = Block(
        type_id=10,  # HoursDigits (digit-suffixed, so V2 stores raw RGB565 without RLE bugs)
        black_is_transparent=False,
        frames=[Frame(img)],
        text_config=TextLayerConfig(enabled=True, antialias=False, frame_texts=["0"]),
    )
    project.blocks[10] = blk

    out_path = str(tmp_path / f"text_v{version}.bin")
    writer.write_bin(project, out_path, version=version)
    decoded, _report = reader.read_bin(out_path)

    out_blk = decoded.blocks[10]
    assert out_blk.black_is_transparent is True
    out_arr = np.asarray(out_blk.frames[0].image.convert("RGBA"))
    # Transparent pixel (0, 0) must be composited to pure black, not solid white
    assert tuple(out_arr[0, 0, :3].tolist()) == (0, 0, 0)
    # Opaque white pixel (1, 1) must remain white
    assert tuple(out_arr[1, 1, :3].tolist()) == (255, 255, 255)


def test_v2_sidecar_load_renders_opaque_black_bg_and_ticks_black_is_transparent(tmp_path: Path):
    _get_app()
    cfg = TextLayerConfig(
        enabled=True,
        font_family="Sans Serif",
        font_size=14,
        color="#FFFFFF",
        antialias=False,
        auto_size=True,
        frame_texts=["0"],
    )
    project = Project(compression_version=2)
    project.blocks[10] = Block(type_id=10, black_is_transparent=False, text_config=cfg)
    bin_path = str(tmp_path / "v2_wysiwyg.bin")
    sidecar.save_sidecar(project, bin_path)

    loaded = Project(compression_version=2)
    loaded.blocks[10] = Block(type_id=10, black_is_transparent=False)
    assert sidecar.load_sidecar(loaded, bin_path) is True

    blk = loaded.blocks[10]
    assert blk.black_is_transparent is True
    assert len(blk.frames) == 1
    arr = np.asarray(blk.frames[0].image.convert("RGBA"))
    # All pixels should be fully opaque (alpha == 255), with black background at corners
    assert (arr[:, :, 3] == 255).all()
    assert tuple(arr[0, 0, :3].tolist()) == (0, 0, 0)
