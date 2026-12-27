"""Layers / block tree panel."""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Union

from PyQt6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QIcon, QImage, QKeySequence, QPainter, QPen, QPixmap, QPolygonF, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..model import block_schema
from ..model.block import Block, Project
from ..rendering.text_frames import supports_text_rendering

COL_VISIBLE, COL_LOCKED, COL_NAME, COL_ID, COL_FRAMES = range(5)

_ROLE_TYPE_ID = Qt.ItemDataRole.UserRole
_ROLE_VISIBLE = Qt.ItemDataRole.UserRole + 1
_ROLE_LOCKED = Qt.ItemDataRole.UserRole + 2


def _make_add_layer_icon(size: int = 16) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#e0e0e0"), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolygon(QPolygonF([QPointF(8.0, 2.0), QPointF(14.0, 5.5), QPointF(8.0, 9.0), QPointF(2.0, 5.5)]))
    painter.drawLine(QPointF(2.0, 9.0), QPointF(8.0, 12.5))
    painter.drawLine(QPointF(8.0, 12.5), QPointF(10.5, 11.0))
    painter.drawLine(QPointF(12.0, 9.8), QPointF(12.0, 14.8))
    painter.drawLine(QPointF(9.5, 12.3), QPointF(14.5, 12.3))
    painter.end()
    return QIcon(pixmap)


def _make_duplicate_icon(size: int = 16) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#e0e0e0"), 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    # Back square
    painter.drawRoundedRect(QRectF(2.0, 2.0, 8.5, 8.5), 1.5, 1.5)
    # Front square
    painter.setBrush(QColor("#26272e"))
    painter.drawRoundedRect(QRectF(5.5, 5.5, 8.5, 8.5), 1.5, 1.5)
    painter.end()
    return QIcon(pixmap)


def _make_duplicate_frames_icon(size: int = 16) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#e0e0e0"), 1.25, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    # Back frame
    painter.drawRoundedRect(QRectF(2.0, 2.5, 8.5, 7.5), 1.3, 1.3)
    # Front filmstrip frame
    painter.setBrush(QColor("#26272e"))
    painter.drawRoundedRect(QRectF(5.5, 6.0, 8.5, 7.5), 1.3, 1.3)
    painter.drawLine(QPointF(7.8, 6.0), QPointF(7.8, 13.5))
    painter.drawLine(QPointF(11.7, 6.0), QPointF(11.7, 13.5))
    painter.end()
    return QIcon(pixmap)


def _make_solo_icon(size: int = 16) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor("#e0e0e0")
    painter.setPen(QPen(color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    # Target ring + center dot (isolate single layer)
    painter.drawEllipse(QPointF(8.0, 8.0), 5.2, 5.2)
    painter.setBrush(color)
    painter.drawEllipse(QPointF(8.0, 8.0), 1.9, 1.9)
    painter.end()
    return QIcon(pixmap)


def _make_eye_all_icon(visible: bool, size: int = 16) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor("#e0e0e0") if visible else QColor("#8c8e99")
    painter.setPen(QPen(color, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    # Subtle second-layer arc above to indicate "all"
    painter.drawArc(QRectF(2.5, 1.2, 11.0, 7.5), 25 * 16, 130 * 16)
    # Main eye
    painter.drawArc(QRectF(1.8, 4.2, 12.4, 9.2), 0, 180 * 16)
    painter.drawArc(QRectF(1.8, 4.2, 12.4, 9.2), 180 * 16, 180 * 16)
    if visible:
        painter.setBrush(color)
        painter.drawEllipse(QPointF(8.0, 8.8), 1.9, 1.9)
    else:
        painter.drawLine(QPointF(2.5, 13.8), QPointF(13.5, 3.2))
    painter.end()
    return QIcon(pixmap)


def _make_delete_icon(size: int = 16) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#e57373"), 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    # Lid + handle
    painter.drawLine(QPointF(2.5, 4.5), QPointF(13.5, 4.5))
    painter.drawLine(QPointF(6.0, 2.5), QPointF(10.0, 2.5))
    painter.drawLine(QPointF(6.0, 2.5), QPointF(6.0, 4.5))
    painter.drawLine(QPointF(10.0, 2.5), QPointF(10.0, 4.5))
    # Bin body
    painter.drawRoundedRect(QRectF(4.0, 4.5, 8.0, 9.5), 1.2, 1.2)
    painter.drawLine(QPointF(6.7, 7.0), QPointF(6.7, 11.8))
    painter.drawLine(QPointF(9.3, 7.0), QPointF(9.3, 11.8))
    painter.end()
    return QIcon(pixmap)


def _make_eye_icon(visible: bool, size: int = 16) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor("#d4d6de") if visible else QColor("#5d606c")
    pen = QPen(color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    # Eye outline (two arcs approximated with ellipses/lines)
    painter.drawArc(QRectF(1.5, 3.0, 13.0, 10.0), 0, 180 * 16)
    painter.drawArc(QRectF(1.5, 3.0, 13.0, 10.0), 180 * 16, 180 * 16)
    if visible:
        painter.setBrush(color)
        painter.drawEllipse(QPointF(8.0, 8.0), 2.1, 2.1)
    else:
        painter.drawLine(QPointF(2.5, 13.5), QPointF(13.5, 2.5))
    painter.end()
    return QIcon(pixmap)


def _make_lock_icon(locked: bool, size: int = 16) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor("#f0b45a") if locked else QColor("#525560")
    pen = QPen(color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if locked:
        # Closed shackle
        painter.drawArc(QRectF(5.0, 2.0, 6.0, 6.5), 0, 180 * 16)
        painter.drawLine(QPointF(5.0, 5.2), QPointF(5.0, 7.5))
        painter.drawLine(QPointF(11.0, 5.2), QPointF(11.0, 7.5))
        painter.setBrush(QColor(240, 180, 90, 55))
        painter.drawRoundedRect(QRectF(3.5, 7.5, 9.0, 6.5), 1.5, 1.5)
    else:
        # Open shackle (subtle)
        painter.drawArc(QRectF(5.0, 2.0, 6.0, 6.5), 35 * 16, 145 * 16)
        painter.drawLine(QPointF(5.0, 5.2), QPointF(5.0, 7.5))
        painter.drawRoundedRect(QRectF(3.5, 7.5, 9.0, 6.5), 1.5, 1.5)
    painter.end()
    return QIcon(pixmap)


def _layer_type_color(block: Block) -> QColor:
    """Return a cohesive dark-theme accent color for a block's layer category."""
    if block.is_hand:
        return QColor("#7ba3f5")  # Cornflower blue
    if block_schema.compound_digit_count(block.name) is not None:
        return QColor("#4fc3f7")  # Sky cyan
    if block.name.endswith("Digits"):
        return QColor("#4db6ac")  # Mint teal
    if (block.text_config is not None and block.text_config.enabled) or supports_text_rendering(block.name):
        return QColor("#9ccc65")  # Fresh sage green
    if block.name == "Animation":
        return QColor("#b39ddb")  # Soft lavender
    if block.type_id in (block_schema.BACKGROUND_ID, block_schema.PREVIEW_ID):
        return QColor("#ffb74d")  # Warm amber
    return QColor("#f48fb1")  # Soft rose (graphics / icons)


def _draw_seven_seg_8(painter: QPainter, x: float, y: float, w: float, h: float) -> None:
    mid_y = y + h / 2.0
    painter.drawLine(QPointF(x, y), QPointF(x + w, y))
    painter.drawLine(QPointF(x, mid_y), QPointF(x + w, mid_y))
    painter.drawLine(QPointF(x, y + h), QPointF(x + w, y + h))
    painter.drawLine(QPointF(x, y), QPointF(x, y + h))
    painter.drawLine(QPointF(x + w, y), QPointF(x + w, y + h))


def _make_block_thumbnail(block: Block, size: int = 16) -> QIcon:
    """Create a 16x16 preview thumbnail or type badge for a block."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    if block.frames:
        frame_idx = 0
        if (
            block_schema.compound_digit_count(block.name) is not None
            and 0 <= block.digit_glyph_offset < len(block.frames)
        ):
            frame_idx = block.digit_glyph_offset
        img = block.frames[frame_idx].image.convert("RGBA")
        w, h = img.size
        if w > 0 and h > 0:
            scale = min(size / w, size / h)
            nw = max(1, int(round(w * scale)))
            nh = max(1, int(round(h * scale)))
            thumb = img.resize((nw, nh))
            raw = thumb.tobytes("raw", "RGBA")
            qimg = QImage(raw, nw, nh, QImage.Format.Format_RGBA8888)
            painter = QPainter(pixmap)
            painter.drawImage((size - nw) // 2, (size - nh) // 2, qimg)
            painter.end()
            return QIcon(pixmap)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    type_color = _layer_type_color(block)
    if block.uses_background_color and block.background_color:
        painter.setPen(QPen(QColor("#888a96"), 1.0))
        painter.setBrush(QColor(block.background_color))
        painter.drawRoundedRect(QRectF(2.0, 2.0, 12.0, 12.0), 2.5, 2.5)
    elif block.is_hand:
        painter.setPen(QPen(type_color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawEllipse(QRectF(2.0, 2.0, 12.0, 12.0))
        painter.drawLine(QPointF(8.0, 8.0), QPointF(8.0, 4.2))
        painter.drawLine(QPointF(8.0, 8.0), QPointF(11.0, 8.0))
    elif block_schema.compound_digit_count(block.name) is not None:
        painter.setPen(QPen(type_color, 1.25, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        _draw_seven_seg_8(painter, 1.8, 3.0, 4.8, 10.0)
        _draw_seven_seg_8(painter, 9.4, 3.0, 4.8, 10.0)
    elif block.name.endswith("Digits"):
        painter.setPen(QPen(type_color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        _draw_seven_seg_8(painter, 4.5, 2.5, 7.0, 11.0)
    elif (block.text_config is not None and block.text_config.enabled) or supports_text_rendering(block.name):
        painter.setPen(QPen(type_color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(3.5, 3.5), QPointF(12.5, 3.5))
        painter.drawLine(QPointF(8.0, 3.5), QPointF(8.0, 13.0))
    elif block.name == "Animation":
        # Filmstrip / play-frame icon for Animation layer
        painter.setPen(QPen(type_color, 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(2.0, 2.5, 12.0, 11.0), 1.8, 1.8)
        # Left and right filmstrip sprocket bars
        painter.drawLine(QPointF(4.4, 2.5), QPointF(4.4, 13.5))
        painter.drawLine(QPointF(11.6, 2.5), QPointF(11.6, 13.5))
        painter.drawLine(QPointF(2.0, 6.2), QPointF(4.4, 6.2))
        painter.drawLine(QPointF(2.0, 9.8), QPointF(4.4, 9.8))
        painter.drawLine(QPointF(11.6, 6.2), QPointF(14.0, 6.2))
        painter.drawLine(QPointF(11.6, 9.8), QPointF(14.0, 9.8))
        # Centered play triangle
        painter.setBrush(type_color)
        painter.drawPolygon(QPolygonF([QPointF(6.8, 5.8), QPointF(10.0, 8.0), QPointF(6.8, 10.2)]))
    else:
        # Image placeholder thumbnail for graphics layers
        painter.setPen(QPen(type_color, 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(2.0, 2.5, 12.0, 11.0), 1.8, 1.8)
        painter.drawPolyline(
            QPolygonF([
                QPointF(3.2, 11.8),
                QPointF(6.2, 7.8),
                QPointF(8.8, 10.2),
                QPointF(10.8, 8.4),
                QPointF(12.8, 11.8),
            ])
        )
        painter.setBrush(type_color)
        painter.drawEllipse(QPointF(5.5, 5.4), 1.0, 1.0)
    painter.end()
    return QIcon(pixmap)


class LayersPanel(QWidget):
    block_selected = pyqtSignal(int)
    blocks_selected = pyqtSignal(list)  # list[int]
    visibility_toggled = pyqtSignal(int, bool)
    visibility_many_toggled = pyqtSignal(list, bool)  # list[int], visible
    lock_toggled = pyqtSignal(int, bool)
    lock_many_toggled = pyqtSignal(list, bool)  # list[int], locked
    solo_requested = pyqtSignal(int)
    show_all_requested = pyqtSignal()
    hide_all_requested = pyqtSignal()
    unlock_all_requested = pyqtSignal()
    delete_requested = pyqtSignal(int)
    delete_many_requested = pyqtSignal(list)  # list[int]
    duplicate_requested = pyqtSignal(int)  # legacy: duplicate frames from...
    duplicate_block_requested = pyqtSignal(int)  # clone block into new type_id
    add_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._icon_eye_on = _make_eye_icon(True)
        self._icon_eye_off = _make_eye_icon(False)
        self._icon_eye_all_on = _make_eye_all_icon(True)
        self._icon_eye_all_off = _make_eye_all_icon(False)
        self._icon_lock_on = _make_lock_icon(True)
        self._icon_lock_off = _make_lock_icon(False)
        self._icon_duplicate = _make_duplicate_icon()
        self._icon_duplicate_frames = _make_duplicate_frames_icon()
        self._icon_solo = _make_solo_icon()
        self._icon_delete = _make_delete_icon()
        self._block_locked_map: Dict[int, bool] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(5)
        self.tree.setHeaderLabels(["", "", "Block", "ID", "Frames"])
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(0)
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setUniformRowHeights(True)

        header_item = self.tree.headerItem()
        header_item.setIcon(COL_VISIBLE, self._icon_eye_on)
        header_item.setToolTip(COL_VISIBLE, "Visible (hidden layers are excluded from .bin)")
        header_item.setIcon(COL_LOCKED, self._icon_lock_on)
        header_item.setToolTip(COL_LOCKED, "Locked (prevents accidental selection/editing)")
        header_item.setTextAlignment(COL_ID, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        header_item.setTextAlignment(COL_FRAMES, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(24)
        header.setSectionResizeMode(COL_VISIBLE, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(COL_LOCKED, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_ID, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(COL_FRAMES, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(COL_VISIBLE, 28)
        self.tree.setColumnWidth(COL_LOCKED, 28)
        self.tree.setColumnWidth(COL_ID, 36)
        self.tree.setColumnWidth(COL_FRAMES, 50)

        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setAlternatingRowColors(True)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_context_menu)

        self._delete_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.tree)
        self._delete_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._delete_shortcut.activated.connect(self._on_delete_shortcut)

        self._select_all_shortcut = QShortcut(QKeySequence.StandardKey.SelectAll, self.tree)
        self._select_all_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._select_all_shortcut.activated.connect(self.tree.selectAll)

        self._duplicate_shortcut = QShortcut(QKeySequence("Ctrl+D"), self.tree)
        self._duplicate_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._duplicate_shortcut.activated.connect(self._on_duplicate_clicked)

        self._vis_shortcut = QShortcut(QKeySequence(Qt.Key.Key_V), self.tree)
        self._vis_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._vis_shortcut.activated.connect(self._on_toggle_visibility_shortcut)

        self._lock_shortcut = QShortcut(QKeySequence(Qt.Key.Key_L), self.tree)
        self._lock_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._lock_shortcut.activated.connect(self._on_toggle_lock_shortcut)

        layout.addWidget(self.tree, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.add_btn = QPushButton("Add Block")
        self.add_btn.setIcon(_make_add_layer_icon())
        self.add_btn.setToolTip("Add a new block to the watch face")
        self.add_btn.clicked.connect(self.add_requested.emit)
        btn_row.addWidget(self.add_btn)

        self.duplicate_btn = QPushButton("Duplicate")
        self.duplicate_btn.setIcon(_make_duplicate_icon())
        self.duplicate_btn.setToolTip("Duplicate selected block into a new block type (Ctrl+D)")
        self.duplicate_btn.setEnabled(False)
        self.duplicate_btn.clicked.connect(self._on_duplicate_clicked)
        btn_row.addWidget(self.duplicate_btn)

        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setIcon(_make_delete_icon())
        self.delete_btn.setToolTip("Delete selected unlocked block(s) (Del)")
        self.delete_btn.setEnabled(False)
        self.delete_btn.clicked.connect(self._on_delete_shortcut)
        btn_row.addWidget(self.delete_btn)

        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        self.footer_label = QLabel("0 blocks")
        self.footer_label.setStyleSheet("color: #8c8e99; font-size: 11px; padding: 0 2px;")
        layout.addWidget(self.footer_label)

        self._updating = False

    def selected_type_ids(self) -> List[int]:
        ids: List[int] = []
        for item in self.tree.selectedItems():
            tid = item.data(COL_NAME, _ROLE_TYPE_ID)
            if tid is not None:
                ids.append(int(tid))
        return ids

    def _update_button_states(self) -> None:
        ids = self.selected_type_ids()
        self.duplicate_btn.setEnabled(len(ids) == 1)
        has_unlocked = any(not self._block_locked_map.get(tid, False) for tid in ids)
        self.delete_btn.setEnabled(has_unlocked)

    def select_blocks(self, selected_ids: Optional[Union[int, Iterable[int]]]) -> None:
        """Select the given block IDs in-place without rebuilding the tree."""
        if selected_ids is None:
            id_set = set()
        elif isinstance(selected_ids, int):
            id_set = {selected_ids}
        else:
            id_set = set(selected_ids)
        self._updating = True
        try:
            first_selected: Optional[QTreeWidgetItem] = None
            for i in range(self.tree.topLevelItemCount()):
                item = self.tree.topLevelItem(i)
                tid = item.data(COL_NAME, _ROLE_TYPE_ID)
                should_select = tid in id_set
                if item.isSelected() != should_select:
                    item.setSelected(should_select)
                if should_select and first_selected is None:
                    first_selected = item
            if first_selected is not None:
                self.tree.scrollToItem(first_selected)
        finally:
            self._updating = False
        self._update_button_states()

    def refresh(
        self,
        project: Project,
        selected_ids: Optional[Union[int, Iterable[int]]] = None,
    ) -> None:
        if selected_ids is None:
            id_set = set()
        elif isinstance(selected_ids, int):
            id_set = {selected_ids}
        else:
            id_set = set(selected_ids)

        self._updating = True
        self._block_locked_map.clear()
        total = 0
        hidden_count = 0
        locked_count = 0
        try:
            self.tree.clear()
            dim_brush = QBrush(QColor("#747784"))
            for block in project.layer_panel_blocks():
                total += 1
                is_preview = block.type_id == block_schema.PREVIEW_ID
                if not block.visible and not is_preview:
                    hidden_count += 1
                if block.locked:
                    locked_count += 1
                self._block_locked_map[block.type_id] = block.locked

                item = QTreeWidgetItem(["", "", block.name, str(block.type_id), str(block.images_count)])
                item.setData(COL_NAME, _ROLE_TYPE_ID, block.type_id)
                item.setData(COL_NAME, _ROLE_VISIBLE, block.visible)
                item.setData(COL_NAME, _ROLE_LOCKED, block.locked)

                if is_preview:
                    item.setIcon(COL_VISIBLE, self._icon_eye_on if block.visible else self._icon_eye_off)
                    item.setToolTip(
                        COL_VISIBLE,
                        "Preview shown on top of canvas — click to hide (always saved to .bin)"
                        if block.visible
                        else "Preview hidden from canvas — click to show on top (always saved to .bin)",
                    )
                else:
                    item.setIcon(COL_VISIBLE, self._icon_eye_on if block.visible else self._icon_eye_off)
                    item.setToolTip(
                        COL_VISIBLE,
                        "Visible — click to hide (excluded from .bin)" if block.visible else "Hidden — click to show",
                    )
                item.setIcon(COL_LOCKED, self._icon_lock_on if block.locked else self._icon_lock_off)
                item.setToolTip(
                    COL_LOCKED,
                    "Locked — click to unlock" if block.locked else "Unlocked — click to lock",
                )
                item.setIcon(COL_NAME, _make_block_thumbnail(block))

                item.setTextAlignment(COL_ID, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                item.setTextAlignment(COL_FRAMES, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

                if not block.visible:
                    font = item.font(COL_NAME)
                    font.setItalic(True)
                    for col in (COL_NAME, COL_ID, COL_FRAMES):
                        item.setFont(col, font)
                        item.setForeground(col, dim_brush)
                elif block.text_config is not None and block.text_config.enabled and block.text_config.color:
                    item.setForeground(COL_NAME, QBrush(QColor(block.text_config.color)))
                else:
                    item.setForeground(COL_NAME, QBrush(_layer_type_color(block)))

                self.tree.addTopLevelItem(item)
                if block.type_id in id_set:
                    item.setSelected(True)
        finally:
            self._updating = False

        parts = [f"{total} block" if total == 1 else f"{total} blocks"]
        if hidden_count:
            parts.append(f"{hidden_count} hidden")
        if locked_count:
            parts.append(f"{locked_count} locked")
        self.footer_label.setText(" · ".join(parts))
        self._update_button_states()

    def _on_selection_changed(self) -> None:
        if self._updating:
            return
        ids = self.selected_type_ids()
        self._update_button_states()
        self.blocks_selected.emit(ids)
        if len(ids) == 1:
            self.block_selected.emit(ids[0])

    def _on_item_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        if self._updating:
            return
        type_id = item.data(COL_NAME, _ROLE_TYPE_ID)
        if type_id is None:
            return
        if column == COL_VISIBLE:
            visible = bool(item.data(COL_NAME, _ROLE_VISIBLE))
            self.visibility_toggled.emit(int(type_id), not visible)
        elif column == COL_LOCKED:
            locked = bool(item.data(COL_NAME, _ROLE_LOCKED))
            self.lock_toggled.emit(int(type_id), not locked)

    def _on_duplicate_clicked(self) -> None:
        ids = self.selected_type_ids()
        if len(ids) == 1:
            self.duplicate_block_requested.emit(ids[0])

    def _on_delete_shortcut(self) -> None:
        ids = [tid for tid in self.selected_type_ids() if not self._block_locked_map.get(tid, False)]
        if not ids:
            return
        if len(ids) == 1:
            self.delete_requested.emit(ids[0])
        else:
            self.delete_many_requested.emit(ids)

    def _on_toggle_visibility_shortcut(self) -> None:
        items = self.tree.selectedItems()
        if not items:
            return
        if len(items) == 1:
            tid = int(items[0].data(COL_NAME, _ROLE_TYPE_ID))
            vis = bool(items[0].data(COL_NAME, _ROLE_VISIBLE))
            self.visibility_toggled.emit(tid, not vis)
        else:
            ids = [int(it.data(COL_NAME, _ROLE_TYPE_ID)) for it in items]
            any_visible = any(bool(it.data(COL_NAME, _ROLE_VISIBLE)) for it in items)
            self.visibility_many_toggled.emit(ids, not any_visible)

    def _on_toggle_lock_shortcut(self) -> None:
        items = self.tree.selectedItems()
        if not items:
            return
        if len(items) == 1:
            tid = int(items[0].data(COL_NAME, _ROLE_TYPE_ID))
            locked = bool(items[0].data(COL_NAME, _ROLE_LOCKED))
            self.lock_toggled.emit(tid, not locked)
        else:
            ids = [int(it.data(COL_NAME, _ROLE_TYPE_ID)) for it in items]
            any_unlocked = any(not bool(it.data(COL_NAME, _ROLE_LOCKED)) for it in items)
            self.lock_many_toggled.emit(ids, any_unlocked)

    def _build_context_menu(self, show_header: bool = False):
        selected_items = self.tree.selectedItems()
        ids = self.selected_type_ids()
        if not ids or not selected_items:
            return None, {}

        menu = QMenu(self)
        actions = {}

        if show_header:
            names = [it.text(COL_NAME) for it in selected_items]
            if len(names) == 1:
                header_action = menu.addAction(selected_items[0].icon(COL_NAME), names[0])
            else:
                label = ", ".join(names) if len(names) <= 3 else f"{len(names)} blocks selected"
                header_action = menu.addAction(label)
            header_action.setEnabled(False)
            header_font = header_action.font()
            header_font.setBold(True)
            header_action.setFont(header_font)
            menu.addSeparator()

        if len(ids) == 1:
            tid = ids[0]
            item = selected_items[0]
            visible = bool(item.data(COL_NAME, _ROLE_VISIBLE))
            locked = bool(item.data(COL_NAME, _ROLE_LOCKED))

            dup_block_action = menu.addAction(self._icon_duplicate, "Duplicate block...")
            dup_frames_action = menu.addAction(self._icon_duplicate_frames, "Duplicate frames from...")
            menu.addSeparator()
            vis_action = menu.addAction(
                self._icon_eye_off if visible else self._icon_eye_on,
                "Hide" if visible else "Show",
            )
            solo_action = menu.addAction(self._icon_solo, "Solo (hide others)")
            lock_action = menu.addAction(
                self._icon_lock_off if locked else self._icon_lock_on,
                "Unlock" if locked else "Lock",
            )
            menu.addSeparator()
            show_all_action = menu.addAction(self._icon_eye_all_on, "Show All")
            hide_all_action = menu.addAction(self._icon_eye_all_off, "Hide All")
            unlock_all_action = menu.addAction(self._icon_lock_off, "Unlock All")
            menu.addSeparator()
            del_action = menu.addAction(self._icon_delete, "Delete block")
            del_action.setEnabled(not locked)

            actions = {
                dup_block_action: lambda: self.duplicate_block_requested.emit(tid),
                dup_frames_action: lambda: self.duplicate_requested.emit(tid),
                vis_action: lambda: self.visibility_toggled.emit(tid, not visible),
                solo_action: lambda: self.solo_requested.emit(tid),
                lock_action: lambda: self.lock_toggled.emit(tid, not locked),
                show_all_action: lambda: self.show_all_requested.emit(),
                hide_all_action: lambda: self.hide_all_requested.emit(),
                unlock_all_action: lambda: self.unlock_all_requested.emit(),
                del_action: lambda: self.delete_requested.emit(tid),
            }
        else:
            unlocked_ids = [tid for tid in ids if not self._block_locked_map.get(tid, False)]
            show_action = menu.addAction(self._icon_eye_on, f"Show {len(ids)} blocks")
            hide_action = menu.addAction(self._icon_eye_off, f"Hide {len(ids)} blocks")
            lock_action = menu.addAction(self._icon_lock_on, f"Lock {len(ids)} blocks")
            unlock_action = menu.addAction(self._icon_lock_off, f"Unlock {len(ids)} blocks")
            menu.addSeparator()
            show_all_action = menu.addAction(self._icon_eye_all_on, "Show All")
            hide_all_action = menu.addAction(self._icon_eye_all_off, "Hide All")
            unlock_all_action = menu.addAction(self._icon_lock_off, "Unlock All")
            menu.addSeparator()
            del_action = menu.addAction(self._icon_delete, f"Delete {len(unlocked_ids)} unlocked block(s)")
            del_action.setEnabled(bool(unlocked_ids))

            actions = {
                show_action: lambda: self.visibility_many_toggled.emit(ids, True),
                hide_action: lambda: self.visibility_many_toggled.emit(ids, False),
                lock_action: lambda: self.lock_many_toggled.emit(ids, True),
                unlock_action: lambda: self.lock_many_toggled.emit(ids, False),
                show_all_action: lambda: self.show_all_requested.emit(),
                hide_all_action: lambda: self.hide_all_requested.emit(),
                unlock_all_action: lambda: self.unlock_all_requested.emit(),
            }
            if unlocked_ids:
                actions[del_action] = lambda: self.delete_many_requested.emit(unlocked_ids)

        return menu, actions

    def show_context_menu_for_selection(self, global_pos: QPoint, show_header: bool = False) -> None:
        menu, actions = self._build_context_menu(show_header=show_header)
        if menu is None:
            return
        chosen = menu.exec(global_pos)
        handler = actions.get(chosen)
        if handler is not None:
            handler()

    def _on_context_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if item is None:
            return
        if not item.isSelected():
            self.tree.clearSelection()
            item.setSelected(True)
        self.show_context_menu_for_selection(self.tree.viewport().mapToGlobal(pos), show_header=False)
