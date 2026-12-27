"""Frame strip for the currently selected block: import, replace,
duplicate, delete, reorder, export, and preview playback."""

from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import QPoint, QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..model.block import Block

_IMAGE_EXTS = {".png", ".bmp", ".jpg", ".jpeg", ".gif"}


def _pil_to_icon(image, max_size: int = 64) -> QPixmap:
    image = image.convert("RGBA")
    image.thumbnail((max_size, max_size))
    data = image.tobytes("raw", "RGBA")
    qimg = QImage(data, image.width, image.height, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


def _extract_image_paths(mime_data) -> List[str]:
    paths: List[str] = []
    if mime_data is not None and mime_data.hasUrls():
        for url in mime_data.urls():
            if url.isLocalFile():
                local = url.toLocalFile()
                if any(local.lower().endswith(ext) for ext in _IMAGE_EXTS):
                    paths.append(local)
    return paths


class FrameListWidget(QListWidget):
    """Horizontal frame thumbnail strip with reliable drag-and-drop reordering
    and multi-selection (works for both standard icon items and embedded
    text-frame widgets)."""

    frames_reordered = pyqtSignal(list, int)  # sorted src indices, target insert index
    files_dropped = pyqtSignal(list)  # list[str]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setIconSize(QSize(64, 64))
        self.setFlow(QListWidget.Flow.LeftToRight)
        self.setWrapping(False)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self._drop_index: Optional[int] = None

    def selected_indices(self) -> List[int]:
        return sorted({self.row(item) for item in self.selectedItems() if self.row(item) >= 0})

    def _drop_index_for_pos(self, pos: QPoint) -> int:
        count = self.count()
        if count == 0:
            return 0
        for row in range(count):
            rect = self.visualRect(self.model().index(row, 0))
            if pos.x() < rect.center().x():
                return row
        return count

    def _drop_indicator_rect(self) -> Optional[QRect]:
        if self._drop_index is None or self.count() == 0:
            return None
        if self._drop_index < self.count():
            rect = self.visualRect(self.model().index(self._drop_index, 0))
            x = max(1, rect.left() - 2)
            return QRect(x, rect.top() + 2, 3, max(10, rect.height() - 4))
        rect = self.visualRect(self.model().index(self.count() - 1, 0))
        x = rect.right() + 1
        return QRect(x, rect.top() + 2, 3, max(10, rect.height() - 4))

    def dragEnterEvent(self, event) -> None:
        if event.source() is self:
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        elif _extract_image_paths(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.source() is self:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            self._drop_index = self._drop_index_for_pos(pos)
            self.viewport().update()
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        elif _extract_image_paths(event.mimeData()):
            self._drop_index = None
            self.viewport().update()
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._drop_index = None
        self.viewport().update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        self._drop_index = None
        self.viewport().update()
        if event.source() is self:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            target = self._drop_index_for_pos(pos)
            indices = self.selected_indices()
            if indices:
                self.frames_reordered.emit(indices, target)
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
            return
        paths = _extract_image_paths(event.mimeData())
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()
            return
        event.ignore()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        indicator = self._drop_indicator_rect()
        if indicator is not None:
            painter = QPainter(self.viewport())
            painter.setPen(QPen(Qt.PenStyle.NoPen))
            painter.fillRect(indicator, QColor("#4f8cff"))
            painter.end()


class TimelinePanel(QWidget):
    frame_selected = pyqtSignal(int)
    frames_selected = pyqtSignal(list)  # list[int] sorted selected frame indices
    import_requested = pyqtSignal(str)  # file path -> append as new frame
    replace_requested = pyqtSignal(int, str)  # index, file path
    duplicate_requested = pyqtSignal(int)
    duplicate_many_requested = pyqtSignal(list)  # list[int]
    delete_requested = pyqtSignal(int)
    delete_many_requested = pyqtSignal(list)  # list[int]
    move_requested = pyqtSignal(int, int)  # src, dst (single-item compat)
    reorder_requested = pyqtSignal(list, int)  # src indices, target insert index
    export_requested = pyqtSignal(int, str)
    frame_text_changed = pyqtSignal(int, str)  # index, new text
    play_toggled = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._block: Optional[Block] = None
        self._is_live: bool = False
        self._is_playing: bool = False
        self.setAcceptDrops(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)

        self.list = FrameListWidget()
        self.list.setFixedHeight(100)
        self.list.itemSelectionChanged.connect(self._on_selection_changed)
        self.list.frames_reordered.connect(self._on_frames_reordered)
        self.list.files_dropped.connect(self._on_files_dropped)
        self._delete_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.list)
        self._delete_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        self._delete_shortcut.activated.connect(self._on_delete)
        self._select_all_shortcut = QShortcut(QKeySequence.StandardKey.SelectAll, self.list)
        self._select_all_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        self._select_all_shortcut.activated.connect(self.list.selectAll)
        layout.addWidget(self.list, 1)

        btns = QHBoxLayout()
        self.play_btn = QPushButton("▶ Play")
        self.play_btn.setCheckable(True)
        self.play_btn.setToolTip("Play selected layer animation on canvas (when not in live mode)")
        self.play_btn.toggled.connect(self._on_play_toggled)
        self.import_btn = self._make_button("Import...", "Import image as a new frame", self._on_import)
        self.replace_btn = self._make_button("Replace...", "Replace selected frame with an image", self._on_replace)
        self.duplicate_btn = self._make_button("Duplicate", "Duplicate selected frame(s)", self._on_duplicate)
        self.delete_btn = self._make_button("Delete", "Delete selected frame(s) (Delete)", self._on_delete)
        self.export_btn = self._make_button("Export...", "Export selected frame as PNG", self._on_export)
        for b in (self.play_btn, self.import_btn, self.replace_btn, self.duplicate_btn, self.delete_btn, self.export_btn):
            btns.addWidget(b)
        layout.addLayout(btns)
        self._update_buttons()

    def _make_button(self, label: str, tooltip: str, handler) -> QPushButton:
        b = QPushButton(label)
        b.setToolTip(tooltip)
        b.clicked.connect(handler)
        return b

    def set_live_mode(self, is_live: bool) -> None:
        self._is_live = is_live
        if is_live and self._is_playing:
            self.set_playing(False)
        self._update_buttons()

    def set_playing(self, playing: bool) -> None:
        self._is_playing = playing
        self.play_btn.blockSignals(True)
        self.play_btn.setChecked(playing)
        self.play_btn.setText("■ Stop" if playing else "▶ Play")
        self.play_btn.blockSignals(False)

    def _on_play_toggled(self, checked: bool) -> None:
        self._is_playing = checked
        self.play_btn.setText("■ Stop" if checked else "▶ Play")
        self.play_toggled.emit(checked)

    def selected_indices(self) -> List[int]:
        return self._selected_indices()

    def _selected_indices(self) -> List[int]:
        return self.list.selected_indices()

    def _current_index(self) -> Optional[int]:
        indices = self._selected_indices()
        return indices[0] if indices else None

    def _update_buttons(self) -> None:
        has_block = self._block is not None
        indices = self._selected_indices()
        count = len(indices)
        has_single = has_block and count == 1
        has_any = has_block and count >= 1
        can_play = has_block and not self._is_live and len(self._block.frames) > 1
        self.play_btn.setEnabled(can_play)
        self.import_btn.setEnabled(has_block)
        self.replace_btn.setEnabled(has_single)
        self.duplicate_btn.setEnabled(has_any)
        self.delete_btn.setEnabled(has_any)
        self.delete_btn.setText(f"Delete ({count})" if count > 1 else "Delete")
        self.export_btn.setEnabled(has_single)

    def show_block(self, block: Optional[Block]) -> None:
        prev_block = self._block
        prev_selected = self._selected_indices()
        self._block = block
        self.list.blockSignals(True)
        self.list.clear()
        if block is None:
            self.list.setFixedHeight(100)
            self.list.blockSignals(False)
            self._update_buttons()
            return
        use_text = block.text_config is not None and block.text_config.enabled
        if use_text:
            self.list.setFixedHeight(128)
            texts = block.text_config.frame_texts
            for i, frame in enumerate(block.frames):
                item = QListWidgetItem()
                item.setSizeHint(QSize(84, 112))
                self.list.addItem(item)

                cell = QWidget()
                cell_layout = QVBoxLayout(cell)
                cell_layout.setContentsMargins(2, 2, 2, 2)
                cell_layout.setSpacing(2)

                thumb = QLabel()
                thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
                thumb.setFixedSize(68, 68)
                thumb.setPixmap(_pil_to_icon(frame.image))
                cell_layout.addWidget(thumb, alignment=Qt.AlignmentFlag.AlignHCenter)

                text_val = texts[i] if i < len(texts) else ""
                edit = QLineEdit(text_val)
                edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
                edit.setFixedWidth(74)
                edit.setToolTip(f"Text for frame {i}")
                edit.editingFinished.connect(
                    lambda idx=i, e=edit: self.frame_text_changed.emit(idx, e.text())
                )
                cell_layout.addWidget(edit, alignment=Qt.AlignmentFlag.AlignHCenter)

                self.list.setItemWidget(item, cell)
        else:
            self.list.setFixedHeight(100)
            for i, frame in enumerate(block.frames):
                item = QListWidgetItem(QIcon(_pil_to_icon(frame.image)), str(i))
                self.list.addItem(item)
        if prev_block is not None and prev_block.type_id == block.type_id and prev_selected:
            for idx in prev_selected:
                if 0 <= idx < self.list.count():
                    self.list.item(idx).setSelected(True)
        self.list.blockSignals(False)
        self._update_buttons()

    def _on_selection_changed(self) -> None:
        self._update_buttons()
        indices = self._selected_indices()
        self.frame_selected.emit(indices[0] if indices else -1)
        self.frames_selected.emit(indices)

    def _on_frames_reordered(self, indices: List[int], target: int) -> None:
        self.reorder_requested.emit(indices, target)

    def _on_files_dropped(self, paths: List[str]) -> None:
        for path in paths:
            self.import_requested.emit(path)

    def _on_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import frame image", "", "Images (*.png *.bmp *.jpg *.jpeg *.gif)")
        if path:
            self.import_requested.emit(path)

    def _on_replace(self) -> None:
        idx = self._current_index()
        if idx is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Replace frame image", "", "Images (*.png *.bmp *.jpg *.jpeg *.gif)")
        if path:
            self.replace_requested.emit(idx, path)

    def _on_duplicate(self) -> None:
        indices = self._selected_indices()
        if not indices:
            return
        if len(indices) == 1:
            self.duplicate_requested.emit(indices[0])
        else:
            self.duplicate_many_requested.emit(indices)

    def _on_delete(self) -> None:
        indices = self._selected_indices()
        if not indices:
            return
        if len(indices) == 1:
            self.delete_requested.emit(indices[0])
        else:
            self.delete_many_requested.emit(indices)

    def _on_export(self) -> None:
        idx = self._current_index()
        if idx is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export frame image", f"frame_{idx}.png", "PNG (*.png)")
        if path:
            self.export_requested.emit(idx, path)

    def dragEnterEvent(self, event) -> None:
        if _extract_image_paths(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        paths = _extract_image_paths(event.mimeData())
        if not paths:
            event.ignore()
            return
        for path in paths:
            self.import_requested.emit(path)
        event.acceptProposedAction()
