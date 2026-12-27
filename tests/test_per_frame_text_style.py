"""Tests for per-frame text color and size overrides."""

from PyQt6.QtWidgets import QApplication

from glorydial.formats import sidecar
from glorydial.model.block import Project, TextLayerConfig
from glorydial.rendering.text_frames import render_text_frames
from glorydial.ui.properties import PropertiesPanel


_APP = None


def _get_app():
    global _APP
    if _APP is None:
        _APP = QApplication.instance() or QApplication([])
    return _APP


def test_effective_color_and_size_fallback():
    cfg = TextLayerConfig(
        enabled=True,
        font_size=24,
        color="#FFFFFF",
        frame_texts=["A", "B", "C"],
        frame_colors=[None, "#FF0000"],
        frame_sizes=[None, 40],
    )
    assert cfg.effective_color(0) == "#FFFFFF"
    assert cfg.effective_color(1) == "#FF0000"
    assert cfg.effective_color(2) == "#FFFFFF"
    assert cfg.effective_size(0) == 24
    assert cfg.effective_size(1) == 40
    assert cfg.effective_size(2) == 24


def test_render_text_frames_applies_per_frame_color_and_size():
    _get_app()
    cfg = TextLayerConfig(
        enabled=True,
        font_family="Sans Serif",
        font_size=20,
        color="#FFFFFF",
        auto_size=True,
        frame_texts=["A", "A"],
        frame_colors=["#FF0000", "#0000FF"],
        frame_sizes=[18, 36],
    )
    frames = render_text_frames(cfg)
    assert len(frames) == 2
    assert frames[0].width == frames[1].width
    assert frames[0].height == frames[1].height

    def _avg_rgb(img):
        pixels = getattr(img, "get_flattened_data", img.getdata)()
        px = [p for p in pixels if p[3] > 128]
        assert px
        return (
            sum(p[0] for p in px) / len(px),
            sum(p[1] for p in px) / len(px),
            sum(p[2] for p in px) / len(px),
        )

    r0, _, b0 = _avg_rgb(frames[0].image)
    r1, _, b1 = _avg_rgb(frames[1].image)
    assert r0 > b0
    assert b1 > r1


def test_sidecar_roundtrip_preserves_per_frame_styles(tmp_path):
    _get_app()
    proj = Project()
    blk = proj.add_block(13)
    blk.text_config = TextLayerConfig(
        enabled=True,
        font_size=20,
        color="#FFFFFF",
        frame_texts=["1", "2", "3"],
        frame_colors=[None, "#00FF00", "#FF0000"],
        frame_sizes=[None, 30, 14],
    )
    bin_path = str(tmp_path / "face.bin")
    sidecar.save_sidecar(proj, bin_path)

    proj2 = Project()
    proj2.add_block(13)
    assert sidecar.load_sidecar(proj2, bin_path) is True
    loaded = proj2.blocks[13].text_config
    assert loaded is not None
    assert loaded.frame_colors == [None, "#00FF00", "#FF0000"]
    assert loaded.frame_sizes == [None, 30, 14]


def test_properties_panel_emits_frame_style_only_when_frames_selected():
    _get_app()
    proj = Project()
    blk = proj.add_block(13)
    blk.text_config = TextLayerConfig(
        enabled=True,
        font_size=20,
        color="#FFFFFF",
        frame_texts=["1", "2", "3"],
        frame_colors=[None, "#00FF00", None],
        frame_sizes=[None, 36, None],
    )
    panel = PropertiesPanel()
    panel.show_block(blk)

    frame_events = []
    layer_events = []
    panel.frame_text_style_changed.connect(
        lambda tid, idxs, field, val: frame_events.append((tid, list(idxs), field, val))
    )
    panel.text_config_changed.connect(
        lambda tid, cfg: layer_events.append((tid, cfg))
    )

    # No frame selected -> layer-level update
    panel.text_size_spin.setValue(25)
    assert len(layer_events) == 1
    assert frame_events == []
    # Preserves per-frame overrides on layer-level update
    assert layer_events[0][1].frame_colors == [None, "#00FF00", None]
    assert layer_events[0][1].frame_sizes == [None, 36, None]

    # Select frame 1 -> shows frame 1's effective size/color and emits per-frame signal
    layer_events.clear()
    panel.set_selected_frames([1])
    assert panel.text_size_spin.value() == 36
    assert panel._text_color == "#00FF00"

    panel.text_size_spin.setValue(42)
    assert frame_events == [(13, [1], "font_size", 42)]
    assert layer_events == []

    # Deselect frames -> reverts UI to layer defaults
    panel.set_selected_frames([])
    assert panel.text_size_spin.value() == 20
    assert panel._text_color == "#FFFFFF"
