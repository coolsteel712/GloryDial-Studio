"""Property inspector - editable fields mirror ListViewEdit.java exactly:
X, Y, AnimationSpeed, BlackIsTransparent, and (hands only) ArrowFullLength /
ArrowLengthToCenter / ArrowWidth.
"""

from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPalette, QPixmap
from PyQt6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFontComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSpinBox,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from ..model.block import Block, TextLayerConfig
from ..model import block_schema
from ..rendering.text_frames import (
    FolderFontEntry,
    default_frame_texts,
    supports_text_rendering,
)


class FontPreviewDelegate(QStyledItemDelegate):
    """Renders all 14 digit glyphs in the item's font with a small UI-font label underneath."""

    PREVIEW_GLYPHS = "-./0123456789:"

    def __init__(self, *, is_system_combo: bool = False, parent=None):
        super().__init__(parent)
        self._is_system_combo = is_system_combo

    def _resolve_item(self, index) -> Optional[tuple[str, str]]:
        label = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        if self._is_system_combo:
            return (label, label) if label else None
        data = index.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, tuple) and len(data) >= 1 and data[0]:
            return (str(data[0]), label)
        return None

    def sizeHint(self, option, index) -> QSize:
        resolved = self._resolve_item(index)
        if resolved is None:
            return super().sizeHint(option, index)
        family, label = resolved
        preview_font = QFont(family)
        preview_font.setPixelSize(16)
        label_font = QFont(option.font)
        label_font.setPixelSize(10)
        pm = QFontMetrics(preview_font)
        lm = QFontMetrics(label_font)
        w = max(pm.horizontalAdvance(self.PREVIEW_GLYPHS), lm.horizontalAdvance(label)) + 16
        h = pm.height() + lm.height() + 10
        return QSize(max(180, w), max(38, h))

    def paint(self, painter: QPainter, option, index) -> None:
        resolved = self._resolve_item(index)
        if resolved is None:
            super().paint(painter, option, index)
            return

        family, label = resolved
        painter.save()

        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, option.palette.highlight())
            primary_color = option.palette.color(QPalette.ColorRole.HighlightedText)
            secondary_color = QColor(primary_color)
            secondary_color.setAlpha(190)
        else:
            primary_color = option.palette.color(QPalette.ColorRole.Text)
            secondary_color = QColor("#9a9ba3")

        rect = option.rect.adjusted(8, 4, -8, -4)
        preview_font = QFont(family)
        preview_font.setPixelSize(16)
        label_font = QFont(option.font)
        label_font.setPixelSize(10)

        pm = QFontMetrics(preview_font)
        preview_h = pm.height()
        preview_rect = QRect(rect.left(), rect.top(), rect.width(), preview_h)
        label_rect = QRect(
            rect.left(),
            rect.top() + preview_h + 2,
            rect.width(),
            max(1, rect.height() - preview_h - 2),
        )

        painter.setFont(preview_font)
        painter.setPen(primary_color)
        painter.drawText(
            preview_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.PREVIEW_GLYPHS,
        )

        painter.setFont(label_font)
        painter.setPen(secondary_color)
        elided = QFontMetrics(label_font).elidedText(
            label, Qt.TextElideMode.ElideRight, label_rect.width()
        )
        painter.drawText(
            label_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            elided,
        )

        painter.restore()


class ToggleSwitch(QAbstractButton):
    """Compact pill toggle switch: unchecked = left (o ), checked = right ( o)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(38, 20)

    def sizeHint(self) -> QSize:
        return QSize(38, 20)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        r = h / 2.0

        if not self.isEnabled():
            track_color = QColor("#3a3b42")
            knob_color = QColor("#7a7b82")
        elif self.isChecked():
            track_color = QColor("#4f8cff")
            knob_color = QColor("#ffffff")
        else:
            track_color = QColor("#555761")
            knob_color = QColor("#ffffff")

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_color)
        p.drawRoundedRect(QRectF(0, 0, w, h), r, r)

        margin = 2.5
        knob_d = h - 2 * margin
        knob_x = (w - margin - knob_d) if self.isChecked() else margin
        p.setBrush(knob_color)
        p.drawEllipse(QRectF(knob_x, margin, knob_d, knob_d))
        p.end()


def _make_align_icon(mode: str, size: int = 16) -> QIcon:
    """Draw a crisp 16x16 alignment icon for the Position & Timing panel."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    guide = QColor("#6ca0ff")
    bar = QColor("#e0e2e8")

    if mode == "left":
        p.fillRect(2, 2, 1, 12, guide)
        p.fillRect(4, 4, 9, 3, bar)
        p.fillRect(4, 9, 6, 3, bar)
    elif mode == "center_h":
        p.fillRect(8, 2, 1, 12, guide)
        p.fillRect(3, 4, 11, 3, bar)
        p.fillRect(5, 9, 7, 3, bar)
    elif mode == "right":
        p.fillRect(13, 2, 1, 12, guide)
        p.fillRect(3, 4, 9, 3, bar)
        p.fillRect(6, 9, 6, 3, bar)
    elif mode == "top":
        p.fillRect(2, 2, 12, 1, guide)
        p.fillRect(4, 4, 3, 9, bar)
        p.fillRect(9, 4, 3, 6, bar)
    elif mode == "center_v":
        p.fillRect(2, 8, 12, 1, guide)
        p.fillRect(4, 3, 3, 11, bar)
        p.fillRect(9, 5, 3, 7, bar)
    elif mode == "bottom":
        p.fillRect(2, 13, 12, 1, guide)
        p.fillRect(4, 3, 3, 9, bar)
        p.fillRect(9, 6, 3, 6, bar)
    elif mode == "justify":
        p.fillRect(2, 3, 12, 2, bar)
        p.fillRect(2, 7, 12, 2, bar)
        p.fillRect(2, 11, 12, 2, bar)

    p.end()
    return QIcon(pm)


class PropertiesPanel(QWidget):
    property_changed = pyqtSignal(int, str, object)  # type_id, field name, value
    properties_changed = pyqtSignal(list, str, object)  # list[int], field name, value
    text_config_changed = pyqtSignal(int, object)  # type_id, TextLayerConfig
    text_field_changed = pyqtSignal(list, str, object)  # list[int], field name, value
    frame_text_style_changed = pyqtSignal(int, list, str, object)  # type_id, frame_indices, field, value
    folder_fonts_refresh_requested = pyqtSignal()
    align_requested = pyqtSignal(str)  # "left", "center_h", "right", "top", "center_v", "bottom"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._type_id: Optional[int] = None
        self._block: Optional[Block] = None
        self._blocks: List[Block] = []
        self._type_ids: List[int] = []
        self._selected_frame_indices: List[int] = []
        self._text_color: str = "#FFFFFF"
        self._text_bg_color: Optional[str] = None
        self._bg_color: Optional[str] = None
        self._last_font_source: str = "system"
        self._last_font_file: str = ""
        self._last_font_family: str = "Sans Serif"
        self._last_font_size: int = 32
        self._last_text_color: str = "#FFFFFF"
        self._last_text_antialias: bool = True
        self._last_text_tight_bounds: bool = False
        self._last_text_h_align: str = "center"
        self._last_text_v_align: str = "middle"
        self._multi_align_target: str = "selection"  # "canvas", "selection", "key"
        self._folder_fonts: List[FolderFontEntry] = []
        self._has_bin_folder: bool = False
        self._updating = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        self.title = QLabel("No block selected")
        self.title.setStyleSheet("font-weight: 600; font-size: 15px;")
        layout.addWidget(self.title)

        self.subtitle = QLabel("")
        self.subtitle.setStyleSheet("color: #9a9ba3;")
        layout.addWidget(self.subtitle)

        general_box = QGroupBox("Position && Timing")
        general_layout = QVBoxLayout(general_box)

        self._pos_timing_grid_widget = QWidget()
        self._pos_timing_grid = QGridLayout(self._pos_timing_grid_widget)
        self._pos_timing_grid.setContentsMargins(0, 0, 0, 0)
        self._pos_timing_grid.setHorizontalSpacing(8)
        self._pos_timing_grid.setVerticalSpacing(6)
        self._x_label = QLabel("X")
        self._y_label = QLabel("Y")
        self._anim_label = QLabel("Animation Speed")
        self.x_spin = self._make_spin(-20000, 20000)
        self.y_spin = self._make_spin(-20000, 20000)
        self.anim_spin = self._make_spin(0, 65535)
        general_layout.addWidget(self._pos_timing_grid_widget)

        form = QFormLayout()
        general_layout.addLayout(form)

        align_row = QWidget()
        self._align_grid = QGridLayout(align_row)
        self._align_grid.setContentsMargins(0, 0, 0, 0)
        self._align_grid.setHorizontalSpacing(4)
        self._align_grid.setVerticalSpacing(4)
        self.align_buttons: dict[str, QPushButton] = {}
        self._align_mode_order = ["left", "center_h", "right", "top", "center_v", "bottom"]
        align_specs = [
            ("left", "AlignLeftButton", "Align Left"),
            ("center_h", "AlignCenterHButton", "Align Center Horizontally"),
            ("right", "AlignRightButton", "Align Right"),
            ("top", "AlignTopButton", "Align Top"),
            ("center_v", "AlignCenterVButton", "Align Middle Vertically"),
            ("bottom", "AlignBottomButton", "Align Bottom"),
        ]
        for mode, obj_name, tooltip in align_specs:
            btn = QPushButton()
            btn.setObjectName(obj_name)
            btn.setIcon(_make_align_icon(mode))
            btn.setIconSize(QSize(16, 16))
            btn.setFixedSize(28, 28)
            btn.setToolTip(tooltip)
            btn.clicked.connect(lambda _checked=False, m=mode: self.align_requested.emit(m))
            self.align_buttons[mode] = btn
        form.addRow("Align", align_row)

        align_target_row = QWidget()
        self._align_target_grid = QGridLayout(align_target_row)
        self._align_target_grid.setContentsMargins(0, 0, 0, 0)
        self._align_target_grid.setHorizontalSpacing(8)
        self._align_target_grid.setVerticalSpacing(4)
        self.align_target_group = QButtonGroup(self)
        self.align_target_group.setExclusive(True)
        self.align_to_canvas_radio = QRadioButton("Canvas")
        self.align_to_canvas_radio.setObjectName("AlignToCanvasRadio")
        self.align_to_canvas_radio.setToolTip("Align selected layers to the watchface canvas")
        self.align_to_selection_radio = QRadioButton("Selection")
        self.align_to_selection_radio.setObjectName("AlignToSelectionRadio")
        self.align_to_selection_radio.setToolTip("Align selected layers to each other's bounding box")
        self.align_to_key_radio = QRadioButton("Key layer")
        self.align_to_key_radio.setObjectName("AlignToKeyRadio")
        self.align_to_key_radio.setToolTip("Align selected layers to the first selected layer")
        self.align_to_canvas_radio.setChecked(True)
        self.align_to_selection_radio.setEnabled(False)
        self.align_to_key_radio.setEnabled(False)
        for val, rb in (
            ("canvas", self.align_to_canvas_radio),
            ("selection", self.align_to_selection_radio),
            ("key", self.align_to_key_radio),
        ):
            rb.toggled.connect(lambda checked, v=val: self._on_align_target_toggled(checked, v))
            self.align_target_group.addButton(rb)
        form.addRow("Align to", align_target_row)

        layout.addWidget(general_box)

        appearance_box = QGroupBox("Appearance")
        form2 = QFormLayout(appearance_box)
        form2.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.black_transparent_check = QCheckBox("Black is transparent")
        self.black_transparent_check.stateChanged.connect(self._on_black_transparent_changed)
        form2.addRow(self.black_transparent_check)

        self.bg_color_label = QLabel("Background color")
        self.bg_color_row = QWidget()
        bg_color_layout = QHBoxLayout(self.bg_color_row)
        bg_color_layout.setContentsMargins(0, 0, 0, 0)
        bg_color_layout.setSpacing(4)
        self.bg_color_btn = QPushButton("Select color...")
        self.bg_color_btn.setObjectName("BackgroundColorButton")
        self.bg_color_btn.clicked.connect(self._on_pick_bg_color)
        self.bg_color_clear_btn = QPushButton("×")
        self.bg_color_clear_btn.setObjectName("BackgroundColorClearButton")
        self.bg_color_clear_btn.setFixedWidth(28)
        self.bg_color_clear_btn.setToolTip("Clear background color")
        self.bg_color_clear_btn.clicked.connect(self._on_clear_bg_color)
        bg_color_layout.addWidget(self.bg_color_btn, 1)
        bg_color_layout.addWidget(self.bg_color_clear_btn)
        form2.addRow(self.bg_color_label, self.bg_color_row)
        self.bg_color_label.setVisible(False)
        self.bg_color_row.setVisible(False)

        layout.addWidget(appearance_box)

        self.arrow_box = QGroupBox("Hand geometry (ArrowInfo)")
        form3 = QFormLayout(self.arrow_box)
        form3.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.arrow_full_spin = self._make_spin(0, 255)
        self.arrow_center_spin = self._make_spin(0, 255)
        self.arrow_width_spin = self._make_spin(0, 255)
        form3.addRow("Arrow Full Length", self.arrow_full_spin)
        form3.addRow("Arrow Length To Center", self.arrow_center_spin)
        form3.addRow("Arrow Width", self.arrow_width_spin)
        layout.addWidget(self.arrow_box)

        self.digit_box = QGroupBox("Digit glyph pool (preview only)")
        form4 = QFormLayout(self.digit_box)
        form4.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.digit_offset_spin = self._make_spin(-255, 255)
        form4.addRow("Digit '0' is at frame", self.digit_offset_spin)
        digit_hint = QLabel(
            "The file format doesn't record where '0' sits in this\n"
            "block's shared glyph pool - compare against the Frames\n"
            "strip below and adjust if digits look wrong. This only\n"
            "affects the live preview, never the saved .bin."
        )
        digit_hint.setStyleSheet("color: #9a9ba3; font-size: 11px;")
        digit_hint.setWordWrap(True)
        form4.addRow(digit_hint)
        layout.addWidget(self.digit_box)

        self.weekday_box = QGroupBox("Weekday frames (preview only)")
        form_weekday = QFormLayout(self.weekday_box)
        form_weekday.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.weekday_monday_spin = self._make_spin(0, 6)
        self.weekday_monday_spin.setObjectName("WeekdayMondayFrameSpin")
        form_weekday.addRow("Monday is at frame", self.weekday_monday_spin)
        weekday_hint = QLabel(
            "The file format doesn't record which day starts the\n"
            "week - compare against the Frames strip below and\n"
            "adjust if weekdays look shifted. This only affects\n"
            "the live preview, never the saved .bin."
        )
        weekday_hint.setStyleSheet("color: #9a9ba3; font-size: 11px;")
        weekday_hint.setWordWrap(True)
        form_weekday.addRow(weekday_hint)
        layout.addWidget(self.weekday_box)

        self.text_box = QGroupBox("Font / Text layer")
        form5 = QFormLayout(self.text_box)
        form5.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.text_enabled_check = QCheckBox("Use font rendering")
        self.text_enabled_check.stateChanged.connect(self._on_text_enabled_changed)
        form5.addRow(self.text_enabled_check)

        source_aa_row = QWidget()
        self._source_aa_grid = QGridLayout(source_aa_row)
        self._source_aa_grid.setContentsMargins(0, 0, 0, 0)
        self._source_aa_grid.setHorizontalSpacing(6)
        self._source_aa_grid.setVerticalSpacing(4)
        self._source_switch_widget = QWidget()
        source_switch_layout = QHBoxLayout(self._source_switch_widget)
        source_switch_layout.setContentsMargins(0, 0, 0, 0)
        source_switch_layout.setSpacing(6)
        self.text_source_system_lbl = QLabel("System")
        self.text_source_switch = ToggleSwitch()
        self.text_source_switch.setObjectName("FontSourceSwitch")
        self.text_source_switch.setToolTip("Toggle between system fonts and fonts in the current .bin folder")
        self.text_source_switch.toggled.connect(self._on_font_source_toggled)
        self.text_source_folder_lbl = QLabel("Folder")
        source_switch_layout.addWidget(self.text_source_system_lbl)
        source_switch_layout.addWidget(self.text_source_switch)
        source_switch_layout.addWidget(self.text_source_folder_lbl)
        source_switch_layout.addStretch(1)
        self.text_antialias_check = QCheckBox("Anti-aliasing")
        self.text_antialias_check.setObjectName("TextAntialiasCheck")
        self.text_antialias_check.setChecked(True)
        self.text_antialias_check.stateChanged.connect(self._on_text_antialias_changed)
        self.text_folder_refresh_btn = QPushButton()
        self.text_folder_refresh_btn.setObjectName("RescanFolderFontsButton")
        self.text_folder_refresh_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_BrowserReload))
        self.text_folder_refresh_btn.setIconSize(QSize(14, 14))
        self.text_folder_refresh_btn.setFixedWidth(28)
        self.text_folder_refresh_btn.setToolTip("Rescan current .bin folder for fonts")
        self.text_folder_refresh_btn.clicked.connect(self.folder_fonts_refresh_requested.emit)
        form5.addRow("Source", source_aa_row)

        font_container = QWidget()
        font_container_layout = QVBoxLayout(font_container)
        font_container_layout.setContentsMargins(0, 0, 0, 0)
        font_container_layout.setSpacing(0)

        self.text_font_combo = QFontComboBox()
        self.text_font_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.text_font_combo.setMinimumContentsLength(8)
        self.text_font_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.text_font_combo.setItemDelegate(FontPreviewDelegate(is_system_combo=True, parent=self.text_font_combo))
        self.text_font_combo.currentFontChanged.connect(self._on_text_font_changed)
        font_container_layout.addWidget(self.text_font_combo)

        self.text_folder_font_row = QWidget()
        folder_font_layout = QHBoxLayout(self.text_folder_font_row)
        folder_font_layout.setContentsMargins(0, 0, 0, 0)
        folder_font_layout.setSpacing(4)
        self.text_folder_font_combo = QComboBox()
        self.text_folder_font_combo.setObjectName("FolderFontCombo")
        self.text_folder_font_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.text_folder_font_combo.setMinimumContentsLength(8)
        self.text_folder_font_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.text_folder_font_combo.setItemDelegate(FontPreviewDelegate(is_system_combo=False, parent=self.text_folder_font_combo))
        self.text_folder_font_combo.currentIndexChanged.connect(self._on_text_folder_font_changed)
        folder_font_layout.addWidget(self.text_folder_font_combo, 1)
        font_container_layout.addWidget(self.text_folder_font_row)
        self.text_folder_font_row.setVisible(False)

        form5.addRow("Font", font_container)

        text_align_row = QWidget()
        self._text_align_grid = QGridLayout(text_align_row)
        self._text_align_grid.setContentsMargins(0, 0, 0, 0)
        self._text_align_grid.setHorizontalSpacing(8)
        self._text_align_grid.setVerticalSpacing(4)

        self._text_h_align_widget = QWidget()
        text_h_align_layout = QHBoxLayout(self._text_h_align_widget)
        text_h_align_layout.setContentsMargins(0, 0, 0, 0)
        text_h_align_layout.setSpacing(2)
        self.text_h_align_group = QButtonGroup(self)
        self.text_h_align_group.setExclusive(True)
        self.text_h_align_buttons: dict[str, QPushButton] = {}
        for val, icon_mode, obj_name, tip in (
            ("left", "left", "TextHAlignLeftButton", "Horizontal align: Left"),
            ("center", "center_h", "TextHAlignCenterButton", "Horizontal align: Center"),
            ("right", "right", "TextHAlignRightButton", "Horizontal align: Right"),
            ("justify", "justify", "TextHAlignJustifyButton", "Horizontal align: Justified"),
        ):
            btn = QPushButton()
            btn.setObjectName(obj_name)
            btn.setCheckable(True)
            btn.setIcon(_make_align_icon(icon_mode))
            btn.setIconSize(QSize(14, 14))
            btn.setFixedSize(26, 24)
            btn.setToolTip(tip)
            btn.setProperty("align_value", val)
            if val == "center":
                btn.setChecked(True)
            btn.clicked.connect(lambda _checked=False, v=val: self._on_text_h_align_changed(v))
            self.text_h_align_group.addButton(btn)
            self.text_h_align_buttons[val] = btn
            text_h_align_layout.addWidget(btn)

        self._text_v_align_widget = QWidget()
        text_v_align_layout = QHBoxLayout(self._text_v_align_widget)
        text_v_align_layout.setContentsMargins(0, 0, 0, 0)
        text_v_align_layout.setSpacing(2)
        self.text_v_align_group = QButtonGroup(self)
        self.text_v_align_group.setExclusive(True)
        self.text_v_align_buttons: dict[str, QPushButton] = {}
        for val, icon_mode, obj_name, tip in (
            ("top", "top", "TextVAlignTopButton", "Vertical align: Top"),
            ("middle", "center_v", "TextVAlignMiddleButton", "Vertical align: Middle"),
            ("bottom", "bottom", "TextVAlignBottomButton", "Vertical align: Bottom"),
        ):
            btn = QPushButton()
            btn.setObjectName(obj_name)
            btn.setCheckable(True)
            btn.setIcon(_make_align_icon(icon_mode))
            btn.setIconSize(QSize(14, 14))
            btn.setFixedSize(26, 24)
            btn.setToolTip(tip)
            btn.setProperty("align_value", val)
            if val == "middle":
                btn.setChecked(True)
            btn.clicked.connect(lambda _checked=False, v=val: self._on_text_v_align_changed(v))
            self.text_v_align_group.addButton(btn)
            self.text_v_align_buttons[val] = btn
            text_v_align_layout.addWidget(btn)

        form5.addRow("Align", text_align_row)

        size_color_row = QWidget()
        self._size_color_grid = QGridLayout(size_color_row)
        self._size_color_grid.setContentsMargins(0, 0, 0, 0)
        self._size_color_grid.setHorizontalSpacing(6)
        self._size_color_grid.setVerticalSpacing(4)
        self.text_size_spin = QSpinBox()
        self.text_size_spin.setRange(1, 500)
        self.text_size_spin.setSuffix(" px")
        self.text_size_spin.valueChanged.connect(self._on_text_size_changed)
        self._text_color_label = QLabel("Color")
        self.text_color_btn = QPushButton("#FFFFFF")
        self.text_color_btn.clicked.connect(self._on_pick_text_color)
        form5.addRow("Size", size_color_row)

        text_bg_row = QWidget()
        text_bg_layout = QHBoxLayout(text_bg_row)
        text_bg_layout.setContentsMargins(0, 0, 0, 0)
        text_bg_layout.setSpacing(4)
        self.text_bg_color_btn = QPushButton("Transparent")
        self.text_bg_color_btn.setObjectName("TextBgColorButton")
        self.text_bg_color_btn.clicked.connect(self._on_pick_text_bg_color)
        self.text_bg_color_clear_btn = QPushButton("×")
        self.text_bg_color_clear_btn.setObjectName("TextBgColorClearButton")
        self.text_bg_color_clear_btn.setFixedWidth(28)
        self.text_bg_color_clear_btn.setToolTip("Clear background color (transparent)")
        self.text_bg_color_clear_btn.clicked.connect(self._on_clear_text_bg_color)
        text_bg_layout.addWidget(self.text_bg_color_btn, 1)
        text_bg_layout.addWidget(self.text_bg_color_clear_btn)
        form5.addRow("Background", text_bg_row)

        sizing_checks_row = QWidget()
        self._sizing_checks_grid = QGridLayout(sizing_checks_row)
        self._sizing_checks_grid.setContentsMargins(0, 0, 0, 0)
        self._sizing_checks_grid.setHorizontalSpacing(8)
        self._sizing_checks_grid.setVerticalSpacing(4)
        self.text_auto_size_check = QCheckBox("Auto size")
        self.text_auto_size_check.setToolTip("Auto size (pad to largest)")
        self.text_auto_size_check.stateChanged.connect(self._on_text_auto_size_changed)
        self.text_tight_bounds_check = QCheckBox("Fit to glyph pixels")
        self.text_tight_bounds_check.setObjectName("TextTightBoundsCheck")
        self.text_tight_bounds_check.setToolTip("Fit to glyph pixels (ignore line height)")
        self.text_tight_bounds_check.stateChanged.connect(self._on_text_tight_bounds_changed)
        form5.addRow(sizing_checks_row)

        wh_row = QWidget()
        self._wh_grid = QGridLayout(wh_row)
        self._wh_grid.setContentsMargins(0, 0, 0, 0)
        self._wh_grid.setHorizontalSpacing(6)
        self._wh_grid.setVerticalSpacing(4)
        self._text_w_label = QLabel("W")
        self.text_width_spin = QSpinBox()
        self.text_width_spin.setRange(1, 2000)
        self.text_width_spin.setSuffix(" px")
        self.text_width_spin.valueChanged.connect(self._on_text_width_changed)
        self._text_h_label = QLabel("H")
        self.text_height_spin = QSpinBox()
        self.text_height_spin.setRange(1, 2000)
        self.text_height_spin.setSuffix(" px")
        self.text_height_spin.valueChanged.connect(self._on_text_height_changed)
        form5.addRow("Frame", wh_row)

        layout.addWidget(self.text_box)
        self.text_box.setVisible(False)

        self._pos_timing_mode = ""
        self._available_width: Optional[int] = None
        self._update_pos_timing_layout(self.width())

        layout.addStretch(1)
        self.setEnabled(False)

    def _make_spin(self, lo: int, hi: int) -> QSpinBox:
        s = QSpinBox()
        s.setRange(lo, hi)
        s.valueChanged.connect(self._on_spin_changed)
        return s

    def update_responsive_width(self, width: int) -> None:
        self._available_width = width
        self._update_pos_timing_layout(width)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._available_width is None:
            self._update_pos_timing_layout(event.size().width())

    def _update_pos_timing_layout(self, width: int) -> None:
        if width >= 440:
            mode = "wide"
        elif width >= 260:
            mode = "medium"
        else:
            mode = "narrow"

        if mode == self._pos_timing_mode:
            return
        self._pos_timing_mode = mode

        def _clear_grid(g: QGridLayout, max_cols: int = 8) -> None:
            while g.count():
                g.takeAt(0)
            for c in range(max_cols):
                g.setColumnStretch(c, 0)

        # Position & Timing: X / Y on row 0, Animation Speed on its own row
        grid = self._pos_timing_grid
        _clear_grid(grid, 6)
        if mode in ("wide", "medium"):
            grid.addWidget(self._x_label, 0, 0)
            grid.addWidget(self.x_spin, 0, 1)
            grid.addWidget(self._y_label, 0, 2)
            grid.addWidget(self.y_spin, 0, 3)
            grid.addWidget(self._anim_label, 1, 0, 1, 2)
            grid.addWidget(self.anim_spin, 1, 2, 1, 2)
            grid.setColumnStretch(1, 1)
            grid.setColumnStretch(3, 1)
        else:
            grid.addWidget(self._x_label, 0, 0)
            grid.addWidget(self.x_spin, 0, 1)
            grid.addWidget(self._y_label, 1, 0)
            grid.addWidget(self.y_spin, 1, 1)
            grid.addWidget(self._anim_label, 2, 0)
            grid.addWidget(self.anim_spin, 2, 1)
            grid.setColumnStretch(1, 1)

        # Align buttons: 1 row (wide/medium) or 2 rows of 3 (narrow)
        align_grid = self._align_grid
        _clear_grid(align_grid, 7)
        if mode == "narrow":
            for idx, key in enumerate(self._align_mode_order):
                align_grid.addWidget(self.align_buttons[key], idx // 3, idx % 3)
            align_grid.setColumnStretch(3, 1)
        else:
            for idx, key in enumerate(self._align_mode_order):
                align_grid.addWidget(self.align_buttons[key], 0, idx)
            align_grid.setColumnStretch(6, 1)

        # Align to radio buttons: 1 row (wide/medium) or 1 column (narrow)
        target_grid = self._align_target_grid
        _clear_grid(target_grid, 4)
        radios = (
            self.align_to_canvas_radio,
            self.align_to_selection_radio,
            self.align_to_key_radio,
        )
        if mode == "narrow":
            for idx, rb in enumerate(radios):
                target_grid.addWidget(rb, idx, 0)
            target_grid.setColumnStretch(1, 1)
        else:
            for idx, rb in enumerate(radios):
                target_grid.addWidget(rb, 0, idx)
            target_grid.setColumnStretch(3, 1)

        # Text layer: Source + Anti-aliasing + Rescan
        src_grid = self._source_aa_grid
        _clear_grid(src_grid, 4)
        if mode == "narrow":
            src_grid.addWidget(self._source_switch_widget, 0, 0, 1, 2)
            src_grid.addWidget(self.text_antialias_check, 1, 0)
            src_grid.addWidget(self.text_folder_refresh_btn, 1, 1)
            src_grid.setColumnStretch(0, 1)
        else:
            src_grid.addWidget(self._source_switch_widget, 0, 0)
            src_grid.addWidget(self.text_antialias_check, 0, 1)
            src_grid.addWidget(self.text_folder_refresh_btn, 0, 2)
            src_grid.setColumnStretch(0, 1)

        # Text layer: Size + Color
        sc_grid = self._size_color_grid
        _clear_grid(sc_grid, 3)
        if mode == "narrow":
            sc_grid.addWidget(self.text_size_spin, 0, 0, 1, 2)
            sc_grid.addWidget(self._text_color_label, 1, 0)
            sc_grid.addWidget(self.text_color_btn, 1, 1)
            sc_grid.setColumnStretch(1, 1)
        else:
            sc_grid.addWidget(self.text_size_spin, 0, 0)
            sc_grid.addWidget(self._text_color_label, 0, 1)
            sc_grid.addWidget(self.text_color_btn, 0, 2)
            sc_grid.setColumnStretch(0, 1)
            sc_grid.setColumnStretch(2, 1)

        # Text layer: Auto size + Fit to glyph pixels
        chk_grid = self._sizing_checks_grid
        _clear_grid(chk_grid, 3)
        if mode == "narrow":
            chk_grid.addWidget(self.text_auto_size_check, 0, 0)
            chk_grid.addWidget(self.text_tight_bounds_check, 1, 0)
            chk_grid.setColumnStretch(0, 1)
        else:
            chk_grid.addWidget(self.text_auto_size_check, 0, 0)
            chk_grid.addWidget(self.text_tight_bounds_check, 0, 1)
            chk_grid.setColumnStretch(2, 1)

        # Text layer: Horizontal + Vertical align icon groups
        ta_grid = self._text_align_grid
        _clear_grid(ta_grid, 3)
        if mode == "narrow":
            ta_grid.addWidget(self._text_h_align_widget, 0, 0)
            ta_grid.addWidget(self._text_v_align_widget, 1, 0)
            ta_grid.setColumnStretch(1, 1)
        else:
            ta_grid.addWidget(self._text_h_align_widget, 0, 0)
            ta_grid.addWidget(self._text_v_align_widget, 0, 1)
            ta_grid.setColumnStretch(2, 1)

        # Text layer: Frame W / H
        wh_grid = self._wh_grid
        _clear_grid(wh_grid, 4)
        if mode == "narrow":
            wh_grid.addWidget(self._text_w_label, 0, 0)
            wh_grid.addWidget(self.text_width_spin, 0, 1)
            wh_grid.addWidget(self._text_h_label, 1, 0)
            wh_grid.addWidget(self.text_height_spin, 1, 1)
            wh_grid.setColumnStretch(1, 1)
        else:
            wh_grid.addWidget(self._text_w_label, 0, 0)
            wh_grid.addWidget(self.text_width_spin, 0, 1)
            wh_grid.addWidget(self._text_h_label, 0, 2)
            wh_grid.addWidget(self.text_height_spin, 0, 3)
            wh_grid.setColumnStretch(1, 1)
            wh_grid.setColumnStretch(3, 1)

    def _emit(self, field: str, value) -> None:
        if self._updating or not self._type_ids:
            return
        if len(self._type_ids) == 1:
            self.property_changed.emit(self._type_ids[0], field, value)
        else:
            self.properties_changed.emit(list(self._type_ids), field, value)

    def _on_black_transparent_changed(self, state: int) -> None:
        if self._updating or not self._type_ids or state == Qt.CheckState.PartiallyChecked.value:
            return
        self.black_transparent_check.setTristate(False)
        self._emit("black_is_transparent", state == Qt.CheckState.Checked.value)

    def _on_spin_changed(self, _value: int) -> None:
        if self._updating or not self._type_ids:
            return
        sender = self.sender()
        mapping = {
            self.x_spin: "x",
            self.y_spin: "y",
            self.anim_spin: "animation_speed",
            self.arrow_full_spin: "arrow_full_length",
            self.arrow_center_spin: "arrow_length_to_center",
            self.arrow_width_spin: "arrow_width",
            self.digit_offset_spin: "digit_glyph_offset",
            self.weekday_monday_spin: "weekday_monday_frame",
        }
        field = mapping.get(sender)
        if field:
            self._emit(field, sender.value())

    def _on_pick_bg_color(self) -> None:
        if self._type_id is None:
            return
        initial = QColor(self._bg_color) if self._bg_color else QColor("#000000")
        color = QColorDialog.getColor(initial, self, "Select background color")
        if color.isValid():
            self._bg_color = color.name().upper()
            self._update_bg_color_button()
            self._emit("background_color", self._bg_color)

    def _on_clear_bg_color(self) -> None:
        if self._type_id is None or self._bg_color is None:
            return
        self._bg_color = None
        self._update_bg_color_button()
        self._emit("background_color", None)

    def _update_bg_color_button(self) -> None:
        if self._bg_color:
            self.bg_color_btn.setText(self._bg_color)
            self.bg_color_btn.setStyleSheet(
                f"background-color: {self._bg_color}; color: {'#000000' if QColor(self._bg_color).lightness() > 128 else '#FFFFFF'};"
            )
            self.bg_color_clear_btn.setEnabled(True)
        else:
            self.bg_color_btn.setText("Select color...")
            self.bg_color_btn.setStyleSheet("")
            self.bg_color_clear_btn.setEnabled(False)

    def _text_capable_ids(self) -> List[int]:
        return [
            b.type_id
            for b in self._blocks
            if supports_text_rendering(b.name) or b.text_config is not None
        ]

    def _emit_text_field_or_full(self, field: str, value) -> None:
        if self._updating or not self._blocks:
            return
        if len(self._blocks) == 1:
            self._on_text_config_changed()
            return
        ids = self._text_capable_ids()
        if ids:
            self.text_field_changed.emit(ids, field, value)

    def _on_pick_text_color(self) -> None:
        if not self._type_ids:
            return
        initial = QColor(self._text_color)
        color = QColorDialog.getColor(initial, self, "Select text color")
        if color.isValid():
            self._text_color = color.name().upper()
            self._last_text_color = self._text_color
            self._update_color_button()
            if (
                len(self._blocks) == 1
                and self._type_id is not None
                and self._selected_frame_indices
            ):
                self.frame_text_style_changed.emit(
                    self._type_id,
                    list(self._selected_frame_indices),
                    "color",
                    self._text_color,
                )
            else:
                self._emit_text_field_or_full("color", self._text_color)

    def _on_pick_text_bg_color(self) -> None:
        if not self._type_ids:
            return
        initial = QColor(self._text_bg_color) if self._text_bg_color else QColor("#FFFFFF")
        color = QColorDialog.getColor(initial, self, "Select text background color")
        if color.isValid():
            self._text_bg_color = color.name().upper()
            self._update_text_bg_color_button()
            self._emit_text_field_or_full("bg_color", self._text_bg_color)

    def _on_clear_text_bg_color(self) -> None:
        if not self._type_ids or self._text_bg_color is None:
            return
        self._text_bg_color = None
        self._update_text_bg_color_button()
        self._emit_text_field_or_full("bg_color", None)

    def _update_text_bg_color_button(self) -> None:
        enabled = self.text_enabled_check.checkState() != Qt.CheckState.Unchecked
        if self._text_bg_color:
            self.text_bg_color_btn.setText(self._text_bg_color)
            self.text_bg_color_btn.setStyleSheet(
                f"background-color: {self._text_bg_color}; color: {'#000000' if QColor(self._text_bg_color).lightness() > 128 else '#FFFFFF'};"
            )
            self.text_bg_color_clear_btn.setEnabled(enabled)
        else:
            self.text_bg_color_btn.setText("Transparent")
            self.text_bg_color_btn.setStyleSheet("")
            self.text_bg_color_clear_btn.setEnabled(False)

    def _on_text_enabled_changed(self, state: int) -> None:
        if self._updating or not self._blocks or state == Qt.CheckState.PartiallyChecked.value:
            return
        self.text_enabled_check.setTristate(False)
        self._update_text_controls_enabled()
        self._emit_text_field_or_full("enabled", state == Qt.CheckState.Checked.value)

    def _on_text_font_changed(self, font: QFont) -> None:
        if self._updating or not self._blocks:
            return
        self._last_font_source = "system"
        self._last_font_family = font.family()
        self._last_font_file = ""
        self._emit_text_field_or_full("font_system", font.family())

    def _on_text_folder_font_changed(self, _index: int) -> None:
        if self._updating or not self._blocks:
            return
        data = self.text_folder_font_combo.currentData()
        if data is not None:
            font_family, font_file = data
            self._last_font_source = "folder"
            self._last_font_family = font_family
            self._last_font_file = font_file
            self._emit_text_field_or_full("font_folder", (font_family, font_file))
        elif len(self._blocks) == 1:
            self._on_text_config_changed()

    def _on_text_size_changed(self, value: int) -> None:
        if self._updating or not self._blocks:
            return
        self._last_font_size = value
        if (
            len(self._blocks) == 1
            and self._type_id is not None
            and self._selected_frame_indices
        ):
            self.frame_text_style_changed.emit(
                self._type_id,
                list(self._selected_frame_indices),
                "font_size",
                value,
            )
        else:
            self._emit_text_field_or_full("font_size", value)

    def _on_text_antialias_changed(self, state: int) -> None:
        if self._updating or not self._blocks or state == Qt.CheckState.PartiallyChecked.value:
            return
        self.text_antialias_check.setTristate(False)
        checked = state == Qt.CheckState.Checked.value
        self._last_text_antialias = checked
        self._emit_text_field_or_full("antialias", checked)

    def _on_text_auto_size_changed(self, state: int) -> None:
        if self._updating or not self._blocks or state == Qt.CheckState.PartiallyChecked.value:
            return
        self.text_auto_size_check.setTristate(False)
        self._update_text_controls_enabled()
        self._emit_text_field_or_full("auto_size", state == Qt.CheckState.Checked.value)

    def _on_text_tight_bounds_changed(self, state: int) -> None:
        if self._updating or not self._blocks or state == Qt.CheckState.PartiallyChecked.value:
            return
        self.text_tight_bounds_check.setTristate(False)
        checked = state == Qt.CheckState.Checked.value
        self._last_text_tight_bounds = checked
        self._emit_text_field_or_full("tight_bounds", checked)

    def _selected_text_h_align(self) -> str:
        for val, btn in self.text_h_align_buttons.items():
            if btn.isChecked():
                return val
        return "center"

    def _set_text_h_align(self, value: str) -> None:
        target = value if value in self.text_h_align_buttons else "center"
        self.text_h_align_buttons[target].setChecked(True)

    def _selected_text_v_align(self) -> str:
        for val, btn in self.text_v_align_buttons.items():
            if btn.isChecked():
                return val
        return "middle"

    def _set_text_v_align(self, value: str) -> None:
        target = value if value in self.text_v_align_buttons else "middle"
        self.text_v_align_buttons[target].setChecked(True)

    def _on_text_h_align_changed(self, value: str) -> None:
        if self._updating or not self._blocks:
            return
        self._last_text_h_align = value or "center"
        self._emit_text_field_or_full("h_align", self._last_text_h_align)

    def _on_text_v_align_changed(self, value: str) -> None:
        if self._updating or not self._blocks:
            return
        self._last_text_v_align = value or "middle"
        self._emit_text_field_or_full("v_align", self._last_text_v_align)

    def _on_text_width_changed(self, value: int) -> None:
        if self._updating or not self._blocks:
            return
        self._emit_text_field_or_full("width", value)

    def _on_text_height_changed(self, value: int) -> None:
        if self._updating or not self._blocks:
            return
        self._emit_text_field_or_full("height", value)

    def _update_color_button(self) -> None:
        self.text_color_btn.setText(self._text_color)
        self.text_color_btn.setStyleSheet(
            f"background-color: {self._text_color}; color: {'#000000' if QColor(self._text_color).lightness() > 128 else '#FFFFFF'};"
        )

    def set_folder_fonts(self, entries: List[FolderFontEntry], has_folder: bool) -> None:
        """Update the list of fonts discovered in the current .bin's folder."""
        self._folder_fonts = list(entries)
        self._has_bin_folder = has_folder
        was_updating = self._updating
        self._updating = True
        try:
            prev_data = self.text_folder_font_combo.currentData()
            self.text_folder_font_combo.clear()
            if not has_folder:
                self.text_folder_font_combo.addItem("(Save or open a .bin first)", None)
            elif not entries:
                self.text_folder_font_combo.addItem("(No fonts found in .bin folder)", None)
            else:
                for entry in entries:
                    self.text_folder_font_combo.addItem(
                        entry.display_name, (entry.family, entry.source_label)
                    )
                if prev_data is not None:
                    idx = self.text_folder_font_combo.findData(prev_data)
                    if idx >= 0:
                        self.text_folder_font_combo.setCurrentIndex(idx)
            self._update_text_controls_enabled()
        finally:
            self._updating = was_updating

    def _select_folder_font(self, font_file: str, font_family: str) -> None:
        if not self._folder_fonts:
            return
        for i in range(self.text_folder_font_combo.count()):
            data = self.text_folder_font_combo.itemData(i)
            if data is not None and font_file and data[1] == font_file:
                self.text_folder_font_combo.setCurrentIndex(i)
                return
        for i in range(self.text_folder_font_combo.count()):
            data = self.text_folder_font_combo.itemData(i)
            if data is not None and font_family and data[0] == font_family:
                self.text_folder_font_combo.setCurrentIndex(i)
                return

    def _on_font_source_toggled(self, _checked: bool) -> None:
        self._update_text_controls_enabled()
        if self._updating or not self._blocks:
            return
        if len(self._blocks) == 1:
            self._on_text_config_changed()
            return
        use_folder = self.text_source_switch.isChecked()
        if use_folder:
            data = self.text_folder_font_combo.currentData()
            if data is not None:
                self._emit_text_field_or_full("font_folder", (data[0], data[1]))
            else:
                self._emit_text_field_or_full("font_source", "folder")
        else:
            self._emit_text_field_or_full("font_system", self.text_font_combo.currentFont().family())

    def _update_text_controls_enabled(self) -> None:
        enabled = self.text_enabled_check.checkState() != Qt.CheckState.Unchecked
        auto_size = self.text_auto_size_check.checkState() == Qt.CheckState.Checked
        use_folder = self.text_source_switch.isChecked()

        self.text_font_combo.setVisible(not use_folder)
        self.text_folder_font_row.setVisible(use_folder)

        for w in (
            self.text_source_switch,
            self.text_source_system_lbl,
            self.text_source_folder_lbl,
            self.text_font_combo,
            self.text_folder_refresh_btn,
            self.text_size_spin,
            self.text_color_btn,
            self.text_bg_color_btn,
            self.text_antialias_check,
            self.text_auto_size_check,
            self.text_tight_bounds_check,
            *self.text_h_align_buttons.values(),
            *self.text_v_align_buttons.values(),
        ):
            w.setEnabled(enabled)
        self.text_folder_font_combo.setEnabled(enabled and bool(self._folder_fonts))
        self.text_bg_color_clear_btn.setEnabled(enabled and bool(self._text_bg_color))
        self.text_width_spin.setEnabled(enabled and not auto_size)
        self.text_height_spin.setEnabled(enabled and not auto_size)

    def _on_text_config_changed(self, *_args) -> None:
        if self._updating or self._type_id is None or self._block is None:
            return
        self._update_text_controls_enabled()
        existing = self._block.text_config
        texts = (
            list(existing.frame_texts)
            if existing is not None and existing.frame_texts
            else (default_frame_texts(self._block.name) or [""])
        )
        use_folder = self.text_source_switch.isChecked()
        if use_folder:
            data = self.text_folder_font_combo.currentData()
            if data is not None:
                font_family, font_file = data
            else:
                font_family = existing.font_family if existing is not None else "Sans Serif"
                font_file = existing.font_file if existing is not None else ""
            font_source = "folder"
        else:
            font_family = self.text_font_combo.currentFont().family()
            font_file = ""
            font_source = "system"

        auto_size = self.text_auto_size_check.isChecked()
        if auto_size:
            if existing is not None and existing.width > 0 and existing.height > 0:
                cfg_width = existing.width
                cfg_height = existing.height
            else:
                cfg_width = self.text_width_spin.value()
                cfg_height = self.text_height_spin.value()
        elif existing is not None and existing.auto_size and existing.width > 0 and existing.height > 0:
            cfg_width = existing.width
            cfg_height = existing.height
        else:
            cfg_width = self.text_width_spin.value()
            cfg_height = self.text_height_spin.value()

        self._last_font_source = font_source
        self._last_font_file = font_file
        self._last_font_family = font_family
        self._last_font_size = self.text_size_spin.value()
        self._last_text_color = self._text_color
        self._last_text_antialias = self.text_antialias_check.isChecked()
        self._last_text_tight_bounds = self.text_tight_bounds_check.isChecked()
        self._last_text_h_align = self._selected_text_h_align()
        self._last_text_v_align = self._selected_text_v_align()

        cfg = TextLayerConfig(
            enabled=self.text_enabled_check.isChecked(),
            font_source=font_source,
            font_file=font_file,
            font_family=font_family,
            font_size=self.text_size_spin.value(),
            color=self._text_color,
            bg_color=self._text_bg_color,
            antialias=self.text_antialias_check.isChecked(),
            auto_size=auto_size,
            tight_bounds=self.text_tight_bounds_check.isChecked(),
            h_align=self._last_text_h_align,
            v_align=self._last_text_v_align,
            width=cfg_width,
            height=cfg_height,
            frame_texts=texts,
            frame_colors=list(existing.frame_colors) if existing is not None else [],
            frame_sizes=list(existing.frame_sizes) if existing is not None else [],
        )
        self.text_config_changed.emit(self._type_id, cfg)

    def show_block(self, block: Optional[Block]) -> None:
        self.show_blocks([block] if block is not None else [])

    def _set_tristate_check(self, check: QCheckBox, values: List[bool]) -> None:
        unique = set(values)
        if len(unique) == 1:
            check.setTristate(False)
            check.setChecked(next(iter(unique)))
        else:
            check.setTristate(True)
            check.setCheckState(Qt.CheckState.PartiallyChecked)

    def _set_spin_mixed(self, spin: QSpinBox, values: List[int]) -> None:
        spin.setValue(values[0])
        if len(set(values)) > 1:
            spin.setToolTip("Mixed values across selected blocks — editing applies to all")
        else:
            spin.setToolTip("")

    def align_target(self) -> str:
        """Return active alignment reference: 'canvas', 'selection', or 'key'."""
        if self.align_to_canvas_radio.isChecked():
            return "canvas"
        if self.align_to_key_radio.isChecked():
            return "key"
        return "selection"

    def _on_align_target_toggled(self, checked: bool, value: str) -> None:
        if not checked or self._updating:
            return
        if len(self._blocks) >= 2:
            self._multi_align_target = value

    def _update_align_target_controls(self, block_count: int) -> None:
        multi = block_count >= 2
        self.align_to_selection_radio.setEnabled(multi)
        self.align_to_key_radio.setEnabled(multi)
        if multi:
            target = self._multi_align_target
        else:
            target = "canvas"
        if target == "canvas":
            self.align_to_canvas_radio.setChecked(True)
        elif target == "key":
            self.align_to_key_radio.setChecked(True)
        else:
            self.align_to_selection_radio.setChecked(True)

    def set_selected_frames(self, indices: List[int]) -> None:
        """Update selected frame indices for per-frame text color/size editing."""
        self._selected_frame_indices = sorted(i for i in indices if i >= 0)
        if len(self._blocks) != 1 or self._block is None or self._block.text_config is None:
            return
        cfg = self._block.text_config
        was_updating = self._updating
        self._updating = True
        try:
            if self._selected_frame_indices:
                sizes = [cfg.effective_size(i) for i in self._selected_frame_indices]
                self._set_spin_mixed(self.text_size_spin, sizes)
                colors = [cfg.effective_color(i) for i in self._selected_frame_indices]
                self._text_color = colors[0]
                if len(set(colors)) > 1:
                    self.text_color_btn.setToolTip(
                        "Mixed colors across selected frames — editing applies to selected frames"
                    )
                else:
                    self.text_color_btn.setToolTip("")
            else:
                self._set_spin_mixed(self.text_size_spin, [max(1, cfg.font_size)])
                self._text_color = cfg.color or "#FFFFFF"
                self.text_color_btn.setToolTip("")
            self._update_color_button()
        finally:
            self._updating = was_updating

    def show_blocks(self, blocks: List[Block]) -> None:
        self._updating = True
        try:
            prev_type_id = self._type_id if len(self._blocks) == 1 else None
            new_type_id = blocks[0].type_id if len(blocks) == 1 else None
            if new_type_id != prev_type_id:
                self._selected_frame_indices = []
            self._blocks = list(blocks)
            self._type_ids = [b.type_id for b in blocks]
            self._update_align_target_controls(len(blocks))
            if not blocks:
                self._block = None
                self._type_id = None
                self._bg_color = None
                self.title.setText("No block selected")
                self.subtitle.setText("")
                self.bg_color_label.setVisible(False)
                self.bg_color_row.setVisible(False)
                self.digit_box.setVisible(False)
                self.weekday_box.setVisible(False)
                self.text_box.setVisible(False)
                self.setEnabled(False)
                return

            if len(blocks) == 1:
                block = blocks[0]
                self._block = block
                self._type_id = block.type_id
                self.setEnabled(True)
                self.title.setText(block.name)
                self.subtitle.setText(
                    f"Type ID {block.type_id} · {block.images_count} frame(s) · "
                    f"{block.width}x{block.height}"
                )
                self._set_spin_mixed(self.x_spin, [block.x])
                self._set_spin_mixed(self.y_spin, [block.y])
                self._set_spin_mixed(self.anim_spin, [block.animation_speed])
                self._set_tristate_check(self.black_transparent_check, [block.black_is_transparent])
                show_bg_color = (
                    block.type_id == block_schema.BACKGROUND_ID and not block.frames
                )
                self.bg_color_label.setVisible(show_bg_color)
                self.bg_color_row.setVisible(show_bg_color)
                if show_bg_color:
                    self._bg_color = block.background_color
                    self._update_bg_color_button()
                self.arrow_box.setVisible(block.is_hand)
                if block.is_hand:
                    self._set_spin_mixed(self.arrow_full_spin, [block.arrow_full_length])
                    self._set_spin_mixed(self.arrow_center_spin, [block.arrow_length_to_center])
                    self._set_spin_mixed(self.arrow_width_spin, [block.arrow_width])

                is_compound = block_schema.compound_digit_count(block.name) is not None
                self.digit_box.setVisible(is_compound)
                if is_compound:
                    self._set_spin_mixed(self.digit_offset_spin, [block.digit_glyph_offset])

                is_weekday = block.name == "DaysOfWeek"
                self.weekday_box.setVisible(is_weekday)
                if is_weekday:
                    max_frame = (block.images_count - 1) if block.images_count > 0 else 6
                    max_frame = max(max_frame, block.weekday_monday_frame)
                    self.weekday_monday_spin.setRange(0, max(0, max_frame))
                    self._set_spin_mixed(self.weekday_monday_spin, [block.weekday_monday_frame])

                can_text = supports_text_rendering(block.name) or block.text_config is not None
                self.text_box.setVisible(can_text)
                if can_text:
                    cfg = block.text_config
                    if cfg is None:
                        self._set_tristate_check(self.text_enabled_check, [False])
                        use_folder = self._last_font_source == "folder"
                        self.text_source_switch.setChecked(use_folder)
                        if use_folder:
                            self._select_folder_font(self._last_font_file, self._last_font_family)
                        else:
                            self.text_font_combo.setCurrentFont(QFont(self._last_font_family))
                        self._set_spin_mixed(self.text_size_spin, [max(1, self._last_font_size)])
                        self._text_color = self._last_text_color
                        self._text_bg_color = None
                        self._set_tristate_check(self.text_antialias_check, [self._last_text_antialias])
                        self._set_tristate_check(self.text_auto_size_check, [True])
                        self._set_tristate_check(self.text_tight_bounds_check, [self._last_text_tight_bounds])
                        self._set_text_h_align(self._last_text_h_align)
                        self._set_text_v_align(self._last_text_v_align)
                        self._set_spin_mixed(self.text_width_spin, [max(1, block.width or 40)])
                        self._set_spin_mixed(self.text_height_spin, [max(1, block.height or 40)])
                    else:
                        self._set_tristate_check(self.text_enabled_check, [cfg.enabled])
                        use_folder = cfg.font_source == "folder"
                        self.text_source_switch.setChecked(use_folder)
                        if use_folder:
                            self._select_folder_font(cfg.font_file, cfg.font_family)
                        else:
                            self.text_font_combo.setCurrentFont(QFont(cfg.font_family))
                        self._set_spin_mixed(self.text_size_spin, [max(1, cfg.font_size)])
                        self._text_color = cfg.color or "#FFFFFF"
                        self._text_bg_color = cfg.bg_color
                        self._set_tristate_check(self.text_antialias_check, [cfg.antialias])
                        self._set_tristate_check(self.text_auto_size_check, [cfg.auto_size])
                        self._set_tristate_check(self.text_tight_bounds_check, [cfg.tight_bounds])
                        self._set_text_h_align(cfg.h_align or "center")
                        self._set_text_v_align(cfg.v_align or "middle")
                        if cfg.auto_size:
                            self._set_spin_mixed(self.text_width_spin, [max(1, block.width or cfg.width or 40)])
                            self._set_spin_mixed(self.text_height_spin, [max(1, block.height or cfg.height or 40)])
                        else:
                            self._set_spin_mixed(self.text_width_spin, [max(1, cfg.width or block.width or 40)])
                            self._set_spin_mixed(self.text_height_spin, [max(1, cfg.height or block.height or 40)])
                    self._update_color_button()
                    self._update_text_bg_color_button()
                    self._update_text_controls_enabled()
                return

            # Multi-block selection
            self._block = blocks[0]
            self._type_id = blocks[0].type_id
            self.setEnabled(True)
            self.title.setText(f"{len(blocks)} blocks selected")
            names = ", ".join(b.name for b in blocks[:4])
            if len(blocks) > 4:
                names += f" +{len(blocks) - 4} more"
            self.subtitle.setText(names)

            self._set_spin_mixed(self.x_spin, [b.x for b in blocks])
            self._set_spin_mixed(self.y_spin, [b.y for b in blocks])
            self._set_spin_mixed(self.anim_spin, [b.animation_speed for b in blocks])
            self._set_tristate_check(self.black_transparent_check, [b.black_is_transparent for b in blocks])

            self.bg_color_label.setVisible(False)
            self.bg_color_row.setVisible(False)

            all_hands = all(b.is_hand for b in blocks)
            self.arrow_box.setVisible(all_hands)
            if all_hands:
                self._set_spin_mixed(self.arrow_full_spin, [b.arrow_full_length for b in blocks])
                self._set_spin_mixed(self.arrow_center_spin, [b.arrow_length_to_center for b in blocks])
                self._set_spin_mixed(self.arrow_width_spin, [b.arrow_width for b in blocks])

            all_compound = all(block_schema.compound_digit_count(b.name) is not None for b in blocks)
            self.digit_box.setVisible(all_compound)
            if all_compound:
                self._set_spin_mixed(self.digit_offset_spin, [b.digit_glyph_offset for b in blocks])

            all_weekday = all(b.name == "DaysOfWeek" for b in blocks)
            self.weekday_box.setVisible(all_weekday)
            if all_weekday:
                max_frame = max(
                    (b.images_count - 1 if b.images_count > 0 else 6) for b in blocks
                )
                max_frame = max(max_frame, *(b.weekday_monday_frame for b in blocks))
                self.weekday_monday_spin.setRange(0, max(0, max_frame))
                self._set_spin_mixed(self.weekday_monday_spin, [b.weekday_monday_frame for b in blocks])

            text_blocks = [b for b in blocks if supports_text_rendering(b.name) or b.text_config is not None]
            self.text_box.setVisible(bool(text_blocks))
            if text_blocks:
                enabled_vals = [bool(b.text_config and b.text_config.enabled) for b in text_blocks]
                self._set_tristate_check(self.text_enabled_check, enabled_vals)

                cfgs = [b.text_config for b in text_blocks if b.text_config is not None]
                first_cfg = cfgs[0] if cfgs else None
                use_folder = (first_cfg.font_source == "folder") if first_cfg else (self._last_font_source == "folder")
                self.text_source_switch.setChecked(use_folder)
                if use_folder:
                    self._select_folder_font(
                        first_cfg.font_file if first_cfg else self._last_font_file,
                        first_cfg.font_family if first_cfg else self._last_font_family,
                    )
                else:
                    self.text_font_combo.setCurrentFont(
                        QFont(first_cfg.font_family if first_cfg else self._last_font_family)
                    )

                sizes = [max(1, c.font_size) for c in cfgs] if cfgs else [max(1, self._last_font_size)]
                self._set_spin_mixed(self.text_size_spin, sizes)

                colors = [c.color or "#FFFFFF" for c in cfgs] if cfgs else [self._last_text_color]
                self._text_color = colors[0]
                self._update_color_button()

                self._text_bg_color = first_cfg.bg_color if first_cfg else None
                self._update_text_bg_color_button()

                aa_vals = [c.antialias for c in cfgs] if cfgs else [self._last_text_antialias]
                self._set_tristate_check(self.text_antialias_check, aa_vals)

                auto_vals = [c.auto_size for c in cfgs] if cfgs else [True]
                self._set_tristate_check(self.text_auto_size_check, auto_vals)

                tight_vals = [c.tight_bounds for c in cfgs] if cfgs else [self._last_text_tight_bounds]
                self._set_tristate_check(self.text_tight_bounds_check, tight_vals)

                h_val = (first_cfg.h_align if first_cfg else self._last_text_h_align) or "center"
                self._set_text_h_align(h_val)
                v_val = (first_cfg.v_align if first_cfg else self._last_text_v_align) or "middle"
                self._set_text_v_align(v_val)

                widths = [
                    max(1, (b.width or (b.text_config.width if b.text_config else 0) or 40))
                    for b in text_blocks
                ]
                heights = [
                    max(1, (b.height or (b.text_config.height if b.text_config else 0) or 40))
                    for b in text_blocks
                ]
                self._set_spin_mixed(self.text_width_spin, widths)
                self._set_spin_mixed(self.text_height_spin, heights)
                self._update_text_controls_enabled()
        finally:
            self._updating = False
