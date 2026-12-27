"""Sidecar JSON persistence for editor-only metadata (font-rendered text layers,
hidden blocks excluded from .bin, and locked layer state)."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from typing import Any, Dict, List

from PIL import Image

from ..model.block import Block, Frame, Project, TextLayerConfig
from ..rendering.text_frames import folder_font_manager, render_text_frames


def sidecar_path(bin_path: str) -> Path:
    return Path(bin_path).with_suffix(".json")


def _encode_frame_png_b64(frame: Frame) -> str:
    buf = io.BytesIO()
    frame.image.convert("RGBA").save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _decode_frame_png_b64(data: str) -> Frame:
    raw = base64.b64decode(data.encode("ascii"))
    img = Image.open(io.BytesIO(raw)).convert("RGBA")
    return Frame(img)


def _serialize_text_config(cfg: TextLayerConfig) -> Dict[str, Any]:
    return {
        "enabled": cfg.enabled,
        "font_source": cfg.font_source,
        "font_file": cfg.font_file,
        "font_family": cfg.font_family,
        "font_size": cfg.font_size,
        "color": cfg.color,
        "bg_color": cfg.bg_color,
        "antialias": cfg.antialias,
        "auto_size": cfg.auto_size,
        "tight_bounds": cfg.tight_bounds,
        "h_align": cfg.h_align,
        "v_align": cfg.v_align,
        "width": cfg.width,
        "height": cfg.height,
        "frame_texts": list(cfg.frame_texts),
        "frame_colors": list(cfg.frame_colors),
        "frame_sizes": list(cfg.frame_sizes),
    }


def _deserialize_text_config(raw: Dict[str, Any]) -> TextLayerConfig:
    raw_colors = raw.get("frame_colors", [])
    frame_colors = [str(c) if c else None for c in raw_colors] if isinstance(raw_colors, list) else []
    raw_sizes = raw.get("frame_sizes", [])
    frame_sizes = [int(s) if s is not None else None for s in raw_sizes] if isinstance(raw_sizes, list) else []
    return TextLayerConfig(
        enabled=bool(raw.get("enabled", False)),
        font_source=str(raw.get("font_source", "system")),
        font_file=str(raw.get("font_file", "")),
        font_family=str(raw.get("font_family", "Sans Serif")),
        font_size=int(raw.get("font_size", 32)),
        color=str(raw.get("color", "#FFFFFF")),
        bg_color=str(raw["bg_color"]) if raw.get("bg_color") else None,
        antialias=bool(raw.get("antialias", True)),
        auto_size=bool(raw.get("auto_size", True)),
        tight_bounds=bool(raw.get("tight_bounds", False)),
        h_align=str(raw.get("h_align", "center")),
        v_align=str(raw.get("v_align", "middle")),
        width=int(raw.get("width", 0)),
        height=int(raw.get("height", 0)),
        frame_texts=[str(t) for t in raw.get("frame_texts", [])],
        frame_colors=frame_colors,
        frame_sizes=frame_sizes,
    )


def save_sidecar(project: Project, bin_path: str) -> Path:
    """Save editor-only metadata to ``<stem>.json`` next to ``bin_path``."""
    out_path = sidecar_path(bin_path)
    text_layers: Dict[str, Dict[str, Any]] = {}
    hidden_blocks: Dict[str, Dict[str, Any]] = {}
    locked_blocks: List[int] = []
    weekday_monday_frames: Dict[str, int] = {}

    for type_id, block in project.blocks.items():
        if block.locked:
            locked_blocks.append(type_id)
        if block.name == "DaysOfWeek" and block.weekday_monday_frame != 1:
            weekday_monday_frames[str(type_id)] = int(block.weekday_monday_frame)
        if block.text_config is not None:
            text_layers[str(type_id)] = _serialize_text_config(block.text_config)
        if not block.visible:
            is_enabled_text = block.text_config is not None and block.text_config.enabled
            entry: Dict[str, Any] = {
                "x": block.x,
                "y": block.y,
                "animation_speed": block.animation_speed,
                "image_index": block.image_index,
                "black_is_transparent": block.black_is_transparent,
                "arrow_full_length": block.arrow_full_length,
                "arrow_length_to_center": block.arrow_length_to_center,
                "arrow_width": block.arrow_width,
                "digit_glyph_offset": block.digit_glyph_offset,
                "weekday_monday_frame": block.weekday_monday_frame,
                "background_color": block.background_color,
                "locked": block.locked,
            }
            if not is_enabled_text and block.frames:
                entry["frames_png_b64"] = [_encode_frame_png_b64(f) for f in block.frames]
            hidden_blocks[str(type_id)] = entry

    payload: Dict[str, Any] = {
        "version": 1,
        "text_layers": text_layers,
    }
    if locked_blocks:
        payload["locked_blocks"] = sorted(locked_blocks)
    if hidden_blocks:
        payload["hidden_blocks"] = hidden_blocks
    if weekday_monday_frames:
        payload["weekday_monday_frames"] = weekday_monday_frames
    bg = project.background_block()
    if bg is not None and bg.uses_background_color:
        payload["background_color"] = bg.background_color
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return out_path


def load_sidecar(project: Project, bin_path: str) -> bool:
    """Load editor-only metadata from ``<stem>.json`` if it exists.

    Returns True if a sidecar file was found and loaded.
    """
    in_path = sidecar_path(bin_path)
    if not in_path.exists():
        return False

    folder_font_manager.load_folder(Path(bin_path).parent)

    with open(in_path, "r", encoding="utf-8") as fh:
        payload = json.load(fh)

    # Restore hidden blocks first so text_layers and locked_blocks apply to them too.
    hidden_blocks = payload.get("hidden_blocks", {})
    if isinstance(hidden_blocks, dict):
        for type_id_str, raw in hidden_blocks.items():
            try:
                type_id = int(type_id_str)
            except ValueError:
                continue
            if not isinstance(raw, dict) or type_id in project.blocks:
                continue
            frames = [
                _decode_frame_png_b64(b64)
                for b64 in raw.get("frames_png_b64", [])
                if isinstance(b64, str)
            ]
            project.blocks[type_id] = Block(
                type_id=type_id,
                x=int(raw.get("x", 0)),
                y=int(raw.get("y", 0)),
                animation_speed=int(raw.get("animation_speed", 0)),
                image_index=int(raw.get("image_index", 0)),
                black_is_transparent=bool(raw.get("black_is_transparent", True)),
                arrow_full_length=int(raw.get("arrow_full_length", 0)),
                arrow_length_to_center=int(raw.get("arrow_length_to_center", 0)),
                arrow_width=int(raw.get("arrow_width", 0)),
                frames=frames,
                visible=False,
                locked=bool(raw.get("locked", False)),
                digit_glyph_offset=int(raw.get("digit_glyph_offset", 0)),
                weekday_monday_frame=int(raw.get("weekday_monday_frame", 1)),
                background_color=raw.get("background_color"),
            )

    locked_blocks = payload.get("locked_blocks", [])
    if isinstance(locked_blocks, list):
        for tid in locked_blocks:
            try:
                block = project.blocks.get(int(tid))
            except (TypeError, ValueError):
                continue
            if block is not None:
                block.locked = True

    weekday_monday_frames = payload.get("weekday_monday_frames", {})
    if isinstance(weekday_monday_frames, dict):
        for type_id_str, raw_idx in weekday_monday_frames.items():
            try:
                block = project.blocks.get(int(type_id_str))
                monday_idx = int(raw_idx)
            except (TypeError, ValueError):
                continue
            if block is not None:
                block.weekday_monday_frame = monday_idx

    bg_color = payload.get("background_color")
    if isinstance(bg_color, str) and bg_color:
        bg = project.background_block()
        if bg is not None:
            bg.background_color = bg_color
            bg.frames = []

    text_layers = payload.get("text_layers", {})
    if not isinstance(text_layers, dict):
        return bool(bg_color or hidden_blocks or locked_blocks)

    for type_id_str, raw in text_layers.items():
        try:
            type_id = int(type_id_str)
        except ValueError:
            continue
        block = project.blocks.get(type_id)
        if block is None or not isinstance(raw, dict):
            continue
        cfg = _deserialize_text_config(raw)
        block.text_config = cfg
        use_black_bg = project.compression_version in (1, 2) and not cfg.bg_color
        if cfg.enabled and cfg.frame_texts:
            block.frames = render_text_frames(cfg, opaque_black_bg=use_black_bg)
            if use_black_bg:
                block.black_is_transparent = True

    return True
