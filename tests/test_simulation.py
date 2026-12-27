"""Regression tests for compound multi-digit block resolution.

Confirmed against EnumZeroNumberBlock.java (the per-block-name "value")
and its real consumer, utilities.getTaxValue() -> CanvasImage.java /
CanvasImageFull.java's `for (i=0;i<count;i++) { ...; x += Width; }`
side-by-side compositing loop. An earlier version of this module
treated blocks like "HoursDigits" as one-frame-per-value blocks, which
this test suite would have caught: for the real Double Circle.bin,
HoursDigits/MinutesDigits share a 14-frame resource, and 24 (a valid
hour-as-single-index in that wrong scheme) doesn't even fit in that
range while a correct 2-digit split always does.
"""

from datetime import datetime

from glorydial.model import block_schema
from glorydial.model.block import Block, Frame
from glorydial.rendering.simulation import SimState, resolve_display_frame_indices
from PIL import Image


def _digit_pool_block(type_id: int, n_frames: int = 14) -> Block:
    b = Block(type_id=type_id)
    for _ in range(n_frames):
        b.frames.append(Frame(Image.new("RGBA", (10, 10))))
    return b


def test_compound_digit_counts_match_enum_zero_number_block():
    # Verified verbatim against EnumZeroNumberBlock.java's per-constant value.
    assert block_schema.COMPOUND_DIGIT_COUNTS == {
        "HoursDigits": 2,
        "MinutesDigits": 2,
        "SecondsDigits": 2,
        "MonthsDigits": 2,
        "DayDigits": 2,
        "PulseDigits": 3,
        "TemperatureDigits": 3,
        "StepsDigits": 5,
        "FullYearDigits": 4,
        "CaloriesDigits": 4,
        "BatteryChargeDigits": 3,
        "KilometresDigits": 5,
    }


def test_already_split_single_digit_blocks_are_not_compound():
    for name in ("HoursTensDigits", "HoursOnesDigits", "PulseHundredsDigits", "YearOnesDigits"):
        assert block_schema.compound_digit_count(name) is None


def test_hours_digits_returns_two_glyphs_not_one_frame_per_hour():
    block = _digit_pool_block(block_schema.block_id("HoursDigits"))
    sim = SimState(dt=datetime(2026, 1, 1, 14, 0, 0), use_12_hour=False)  # 2 PM = 14
    indices = resolve_display_frame_indices(block, sim)
    assert len(indices) == 2
    assert indices == [1, 4]  # tens=1, ones=4 -> "14"


def test_minutes_digits_two_glyphs():
    block = _digit_pool_block(block_schema.block_id("MinutesDigits"))
    sim = SimState(dt=datetime(2026, 1, 1, 0, 4, 0))
    assert resolve_display_frame_indices(block, sim) == [0, 4]  # "04"


def test_steps_digits_five_glyphs():
    block = _digit_pool_block(block_schema.block_id("StepsDigits"))
    sim = SimState(steps=6421)
    assert resolve_display_frame_indices(block, sim) == [0, 6, 4, 2, 1]  # "06421"


def test_full_year_digits_four_glyphs():
    block = _digit_pool_block(block_schema.block_id("FullYearDigits"))
    sim = SimState(dt=datetime(2026, 1, 1))
    assert resolve_display_frame_indices(block, sim) == [2, 0, 2, 6]


def test_non_compound_block_still_returns_single_index():
    block = _digit_pool_block(block_schema.block_id("HoursTensDigits"))
    sim = SimState(dt=datetime(2026, 1, 1, 14, 0, 0))
    indices = resolve_display_frame_indices(block, sim)
    assert indices == [1]  # tens digit of 14


def test_digit_indices_are_clamped_to_available_frames():
    block = _digit_pool_block(block_schema.block_id("StepsDigits"), n_frames=5)  # only 0-4 available
    sim = SimState(steps=99999)
    indices = resolve_display_frame_indices(block, sim)
    assert all(0 <= i <= 4 for i in indices)


def test_renderer_places_digit_glyphs_side_by_side():
    from glorydial.model.block import Project
    from glorydial.rendering.renderer import render

    project = Project(screen_width=100, screen_height=50)
    block = project.add_block(block_schema.block_id("HoursDigits"))
    block.x, block.y = 10, 10
    block.black_is_transparent = False
    red = Image.new("RGBA", (8, 12), (255, 0, 0, 255))
    blue = Image.new("RGBA", (8, 12), (0, 0, 255, 255))
    for i in range(10):
        block.frames.append(Frame(red.copy() if i != 4 else blue.copy()))
    for _ in range(4):  # pad up toward a 14-frame pool like the real sample
        block.frames.append(Frame(Image.new("RGBA", (8, 12))))

    sim = SimState(dt=datetime(2026, 1, 1, 4, 0, 0), use_12_hour=False)  # hour "04" -> tens=0(red), ones=4(blue)
    img = render(project, sim)
    # tens digit (frame 0, red) drawn at x=10; ones digit (frame 4, blue) at x=18
    assert img.getpixel((12, 15))[:3] == (255, 0, 0)
    assert img.getpixel((20, 15))[:3] == (0, 0, 255)


def test_days_of_week_default_texts_start_on_sunday():
    from glorydial.rendering.text_frames import default_frame_texts

    assert default_frame_texts("DaysOfWeek") == [
        "SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT",
    ]


def test_days_of_week_simulation_respects_weekday_monday_frame():
    block = _digit_pool_block(block_schema.block_id("DaysOfWeek"), n_frames=7)
    # 2026-01-04 is Sunday, 2026-01-05 is Monday, 2026-01-10 is Saturday
    sun = SimState(dt=datetime(2026, 1, 4))
    mon = SimState(dt=datetime(2026, 1, 5))
    sat = SimState(dt=datetime(2026, 1, 10))

    # Default weekday_monday_frame == 1 -> SUN=0, MON=1, ..., SAT=6
    assert block.weekday_monday_frame == 1
    assert resolve_display_frame_indices(block, sun) == [0]
    assert resolve_display_frame_indices(block, mon) == [1]
    assert resolve_display_frame_indices(block, sat) == [6]

    # When Monday is at frame 0 -> MON=0, ..., SAT=5, SUN=6
    block.weekday_monday_frame = 0
    assert resolve_display_frame_indices(block, mon) == [0]
    assert resolve_display_frame_indices(block, sat) == [5]
    assert resolve_display_frame_indices(block, sun) == [6]


def test_days_of_week_simulation_multi_language_banks():
    block = _digit_pool_block(block_schema.block_id("DaysOfWeek"), n_frames=14)
    # 2026-01-04 is Sunday, 2026-01-05 is Monday, 2026-01-06 is Tuesday, 2026-01-10 is Saturday
    sun = SimState(dt=datetime(2026, 1, 4))
    mon = SimState(dt=datetime(2026, 1, 5))
    tue = SimState(dt=datetime(2026, 1, 6))
    sat = SimState(dt=datetime(2026, 1, 10))

    # Second language bank (frames 7..13) with SUN=7, MON=8, ..., SAT=13
    block.weekday_monday_frame = 8
    assert resolve_display_frame_indices(block, sun) == [7]
    assert resolve_display_frame_indices(block, mon) == [8]
    assert resolve_display_frame_indices(block, tue) == [9]
    assert resolve_display_frame_indices(block, sat) == [13]

    # Second language bank (frames 7..13) with MON=7, ..., SAT=12, SUN=13
    block.weekday_monday_frame = 7
    assert resolve_display_frame_indices(block, mon) == [7]
    assert resolve_display_frame_indices(block, tue) == [8]
    assert resolve_display_frame_indices(block, sat) == [12]
    assert resolve_display_frame_indices(block, sun) == [13]

    # Arbitrary wrap within second bank (MON=13 -> TUE=7, SUN=12)
    block.weekday_monday_frame = 13
    assert resolve_display_frame_indices(block, mon) == [13]
    assert resolve_display_frame_indices(block, tue) == [7]
    assert resolve_display_frame_indices(block, sun) == [12]


def test_weekday_monday_frame_ui_and_sidecar(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    from glorydial.formats import sidecar
    from glorydial.model.block import Project
    from glorydial.ui.properties import PropertiesPanel

    _app = QApplication.instance() or QApplication([])
    proj = Project()
    dow = proj.add_block(block_schema.block_id("DaysOfWeek"))
    hrs = proj.add_block(block_schema.block_id("HoursDigits"))

    panel = PropertiesPanel()
    panel.show_block(dow)
    assert not panel.weekday_box.isHidden()
    assert panel.weekday_monday_spin.value() == 1

    emitted = []
    panel.property_changed.connect(lambda tid, field, val: emitted.append((tid, field, val)))
    panel.weekday_monday_spin.setValue(0)
    assert emitted == [(dow.type_id, "weekday_monday_frame", 0)]

    # With 14 frames (e.g., two languages 0..6 and 7..13), spinbox allows 0..13
    for _ in range(14):
        dow.frames.append(Frame(Image.new("RGBA", (10, 10))))
    panel.show_block(dow)
    assert panel.weekday_monday_spin.minimum() == 0
    assert panel.weekday_monday_spin.maximum() == 13
    panel.weekday_monday_spin.setValue(8)
    assert emitted[-1] == (dow.type_id, "weekday_monday_frame", 8)

    panel.show_block(hrs)
    assert panel.weekday_box.isHidden()

    # Sidecar round-trip preserves non-default weekday_monday_frame
    dow.weekday_monday_frame = 0
    bin_path = str(tmp_path / "face.bin")
    sidecar.save_sidecar(proj, bin_path)

    proj2 = Project()
    dow2 = proj2.add_block(block_schema.block_id("DaysOfWeek"))
    assert dow2.weekday_monday_frame == 1
    assert sidecar.load_sidecar(proj2, bin_path) is True
    assert dow2.weekday_monday_frame == 0
