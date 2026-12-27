"""GloryDial Studio main window."""

from __future__ import annotations

from pathlib import Path
import time
from typing import List, Optional, Tuple, Union

from PIL import Image, ImageSequence
from PyQt6.QtCore import QEvent, QPointF, QRectF, QSettings, QTimer, Qt
from PyQt6.QtGui import QAction, QColor, QIcon, QKeySequence, QPainter, QPen, QPixmap, QPolygonF, QUndoStack
from PyQt6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QStatusBar,
    QStyle,
    QToolBar,
    QWidget,
)

from ..formats import reader, sidecar, writer
from ..formats.errors import ValidationError
from ..model import block_schema
from ..model.block import Block, Frame, Project, ProjectHeader, TextLayerConfig
from ..model.device import Device, DeviceDatabase
from ..rendering.simulation import SimState, animation_speed_to_fps
from ..rendering.text_frames import default_frame_texts, folder_font_manager, render_text_frames
from .canvas import WatchCanvasView
from .dialogs.add_block_dialog import AddBlockDialog
from .dialogs.device_manager import DeviceManagerDialog
from .dialogs.new_project_dialog import NewProjectDialog
from .layers import LayersPanel
from .properties import PropertiesPanel, _make_align_icon
from .simulation_panel import SimulationPanel
from .style import DARK_QSS
from .timeline import TimelinePanel
from .undo_commands import (
    AddBlockCommand,
    DeleteBlockCommand,
    DeleteBlocksCommand,
    DuplicateBlockCommand,
    MoveBlockCommand,
    MoveBlocksCommand,
    ReplaceFramesCommand,
    SetBlocksPropertyCommand,
    SetPropertyCommand,
    SetTextConfigCommand,
    ToggleLockCommand,
    ToggleVisibilityCommand,
)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GloryDial Studio")
        self.resize(1440, 900)

        self.device_db = DeviceDatabase()
        self.project = self._make_blank_project()
        self.current_path: Optional[str] = None
        self._last_open_dir: str = ""
        self._selected_type_ids: List[int] = []
        self.undo_stack = QUndoStack(self)
        self.undo_stack.cleanChanged.connect(self._update_window_title)
        self._bg_anim_start: Optional[float] = None
        self._bg_anim_timer = QTimer(self)
        self._bg_anim_timer.timeout.connect(self._tick_bg_animation)
        self._anim_timers: dict[str, QTimer] = {}
        self._layer_play_timer = QTimer(self)
        self._layer_play_timer.timeout.connect(self._tick_layer_preview)
        self._layer_play_block_id: Optional[int] = None
        self.setAcceptDrops(True)

        self._build_ui()
        self._load_settings()
        self._refresh_folder_fonts()
        self._refresh_all()
        self._update_window_title()

    @property
    def _selected_type_id(self) -> Optional[int]:
        return self._selected_type_ids[0] if self._selected_type_ids else None

    @_selected_type_id.setter
    def _selected_type_id(self, value: Optional[int]) -> None:
        self._selected_type_ids = [value] if value is not None else []

    # ------------------------------------------------------------------
    def _make_blank_project(self) -> Project:
        return Project(header=ProjectHeader(), screen_width=410, screen_height=502, compression_version=3)

    def _build_ui(self) -> None:
        self.canvas = WatchCanvasView()
        self.setCentralWidget(self.canvas)
        self.canvas.blocks_selected.connect(self._on_canvas_selected)
        self.canvas.block_moved.connect(self._on_block_moved)
        self.canvas.blocks_moved.connect(self._on_blocks_moved)
        self.canvas.delete_requested.connect(self._on_delete_blocks)
        self.canvas.context_menu_requested.connect(self._on_canvas_context_menu)

        self.layers_panel = LayersPanel()
        self.layers_panel.blocks_selected.connect(self._on_layers_selected)
        self.layers_panel.visibility_toggled.connect(self._on_visibility_toggled)
        self.layers_panel.visibility_many_toggled.connect(self._on_visibility_many_toggled)
        self.layers_panel.lock_toggled.connect(self._on_lock_toggled)
        self.layers_panel.lock_many_toggled.connect(self._on_lock_many_toggled)
        self.layers_panel.solo_requested.connect(self._on_solo_block)
        self.layers_panel.show_all_requested.connect(self._on_show_all_blocks)
        self.layers_panel.hide_all_requested.connect(self._on_hide_all_blocks)
        self.layers_panel.unlock_all_requested.connect(self._on_unlock_all_blocks)
        self.layers_panel.delete_requested.connect(self._on_delete_block)
        self.layers_panel.delete_many_requested.connect(self._on_delete_blocks)
        self.layers_panel.duplicate_requested.connect(self._on_duplicate_frames_from)
        self.layers_panel.duplicate_block_requested.connect(self._on_duplicate_block)
        self.layers_panel.add_requested.connect(self._on_add_block)
        self.layers_dock = QDockWidget("Layers", self)
        self.layers_dock.setObjectName("LayersDock")
        self.layers_dock.setWidget(self._wrap_in_scroll_area(self.layers_panel))
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.layers_dock)

        self.properties_panel = PropertiesPanel()
        self.properties_panel.property_changed.connect(self._on_property_changed)
        self.properties_panel.properties_changed.connect(self._on_properties_changed)
        self.properties_panel.text_config_changed.connect(self._on_text_config_changed)
        self.properties_panel.text_field_changed.connect(self._on_text_field_changed)
        self.properties_panel.frame_text_style_changed.connect(self._on_frame_text_style_changed)
        self.properties_panel.folder_fonts_refresh_requested.connect(self._refresh_folder_fonts)
        self.properties_panel.align_requested.connect(self._align_selected)
        self.properties_dock = QDockWidget("Properties", self)
        self.properties_dock.setObjectName("PropertiesDock")
        self._properties_scroll = self._wrap_in_scroll_area(self.properties_panel)
        self._properties_scroll.viewport().installEventFilter(self)
        self.properties_dock.setWidget(self._properties_scroll)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.properties_dock)

        self.simulation_panel = SimulationPanel()
        self.simulation_panel.changed.connect(self._on_sim_changed)
        self.sim_dock = QDockWidget("Simulation", self)
        self.sim_dock.setObjectName("SimulationDock")
        self.sim_dock.setWidget(self._wrap_in_scroll_area(self.simulation_panel))
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.sim_dock)

        self.timeline_panel = TimelinePanel()
        self.timeline_panel.frame_selected.connect(self._on_frame_selected)
        self.timeline_panel.frames_selected.connect(self._on_frames_selected)
        self.timeline_panel.import_requested.connect(self._on_frame_import)
        self.timeline_panel.replace_requested.connect(self._on_frame_replace)
        self.timeline_panel.duplicate_requested.connect(self._on_frame_duplicate)
        self.timeline_panel.duplicate_many_requested.connect(self._on_frames_duplicate)
        self.timeline_panel.delete_requested.connect(self._on_frame_delete)
        self.timeline_panel.delete_many_requested.connect(self._on_frames_delete)
        self.timeline_panel.move_requested.connect(self._on_frame_move)
        self.timeline_panel.reorder_requested.connect(self._on_frames_reorder)
        self.timeline_panel.export_requested.connect(self._on_frame_export)
        self.timeline_panel.frame_text_changed.connect(self._on_frame_text_changed)
        self.timeline_panel.play_toggled.connect(self._on_frame_play_toggled)
        self.timeline_dock = QDockWidget("Frames", self)
        self.timeline_dock.setObjectName("FramesDock")
        self.timeline_dock.setWidget(self._wrap_in_scroll_area(self.timeline_panel))
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.timeline_dock)

        self._build_menu_and_toolbar()

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status_label = QLabel()
        self.status.addPermanentWidget(self.status_label)

    def _build_menu_and_toolbar(self) -> None:
        menu = self.menuBar()

        file_menu = menu.addMenu("&File")
        self._add_action(file_menu, "&New...", self._on_new, QKeySequence.StandardKey.New, icon=self._make_new_icon())
        self._add_action(file_menu, "&Open BIN...", self._on_open, QKeySequence.StandardKey.Open, icon=self._make_open_icon())
        self._add_action(file_menu, "&Save", self._on_save, QKeySequence.StandardKey.Save, icon=self._make_save_icon())
        self._add_action(file_menu, "Save &As...", self._on_save_as, QKeySequence.StandardKey.SaveAs, icon=self._make_save_as_icon())
        file_menu.addSeparator()
        self._add_action(file_menu, "Export Preview as PNG...", self._on_export_preview, "Ctrl+Shift+E", icon=self._make_export_icon())
        file_menu.addSeparator()
        self._add_action(file_menu, "&Close", self._on_close, "Ctrl+W", icon=self._make_close_icon())
        file_menu.addSeparator()
        self._add_action(file_menu, "E&xit", self.close, "Ctrl+Q", icon=self._make_exit_icon())

        edit_menu = menu.addMenu("&Edit")
        undo_action = self.undo_stack.createUndoAction(self, "&Undo")
        undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        undo_action.setIcon(self._make_undo_icon())
        edit_menu.addAction(undo_action)
        redo_action = self.undo_stack.createRedoAction(self, "&Redo")
        redo_action.setShortcut(QKeySequence.StandardKey.Redo)
        redo_action.setIcon(self._make_redo_icon())
        edit_menu.addAction(redo_action)
        edit_menu.addSeparator()
        self._add_action(edit_menu, "Align &Left", lambda: self._align_selected("left"), icon=_make_align_icon("left"))
        self._add_action(edit_menu, "Align &Center Horizontally", lambda: self._align_selected("center_h"), icon=_make_align_icon("center_h"))
        self._add_action(edit_menu, "Align &Right", lambda: self._align_selected("right"), icon=_make_align_icon("right"))
        edit_menu.addSeparator()
        self._add_action(edit_menu, "Align &Top", lambda: self._align_selected("top"), icon=_make_align_icon("top"))
        self._add_action(edit_menu, "Align &Middle Vertically", lambda: self._align_selected("center_v"), icon=_make_align_icon("center_v"))
        self._add_action(edit_menu, "Align &Bottom", lambda: self._align_selected("bottom"), icon=_make_align_icon("bottom"))

        device_menu = menu.addMenu("&Device")
        self._add_action(device_menu, "Device &Manager...", self._on_device_manager, icon=self._make_smartwatch_icon())

        view_menu = menu.addMenu("&View")
        self._add_action(view_menu, "Zoom &In", self.canvas.zoom_in, QKeySequence.StandardKey.ZoomIn, icon=self._make_zoom_in_icon())
        self._add_action(view_menu, "Zoom &Out", self.canvas.zoom_out, QKeySequence.StandardKey.ZoomOut, icon=self._make_zoom_out_icon())
        self._add_action(view_menu, "&Actual Size (100%)", self.canvas.reset_zoom, "Ctrl+0", icon=self._make_zoom_reset_icon())
        self._add_action(view_menu, "Fit Canvas", self.canvas.fit_to_view, "Ctrl+1", icon=self._make_fit_canvas_icon())
        view_menu.addSeparator()
        for dock in (self.layers_dock, self.properties_dock, self.sim_dock, self.timeline_dock):
            view_menu.addAction(dock.toggleViewAction())

        help_menu = menu.addMenu("&Help")
        self._add_action(help_menu, "&About", self._on_about, icon=self._make_about_icon())

        toolbar = QToolBar("Main")
        toolbar.setObjectName("MainToolBar")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(toolbar)
        self._add_toolbar_action(
            toolbar,
            "New",
            "Create a new watch face project (Ctrl+N)",
            self._on_new,
            icon=self._make_new_icon(),
        )
        self._add_toolbar_action(
            toolbar,
            "Open",
            "Open a .bin watch face file (Ctrl+O)",
            self._on_open,
            icon=self._make_open_icon(),
        )
        self._add_toolbar_action(
            toolbar,
            "Save",
            "Save the current watch face (Ctrl+S)",
            self._on_save,
            icon=self._make_save_icon(),
        )
        toolbar.addSeparator()
        self._add_toolbar_action(
            toolbar,
            "Add Block",
            "Add a new block to the watch face",
            self._on_add_block,
            icon=self._make_add_layer_icon(),
        )
        toolbar.addSeparator()
        self._add_toolbar_action(
            toolbar,
            "Devices",
            "Open the Device Manager",
            self._on_device_manager,
            icon=self._make_smartwatch_icon(),
        )
        toolbar.addSeparator()
        self.live_action = QAction("Live", self)
        self.live_action.setIcon(self._make_live_icon())
        self.live_action.setCheckable(True)
        self.live_action.setToolTip("Toggle live simulation preview")
        self.live_action.toggled.connect(self.simulation_panel.live_check.setChecked)
        toolbar.addAction(self.live_action)

    def _wrap_in_scroll_area(self, widget: QWidget) -> QScrollArea:
        scroll = QScrollArea(self)
        scroll.setWidget(widget)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        return scroll

    def eventFilter(self, obj, event) -> bool:
        if (
            hasattr(self, "_properties_scroll")
            and obj is self._properties_scroll.viewport()
            and event.type() == QEvent.Type.Resize
        ):
            self.properties_panel.update_responsive_width(event.size().width())
        return super().eventFilter(obj, event)

    def _add_action(self, menu, text, handler, shortcut=None, icon: Optional[QIcon] = None) -> QAction:
        action = QAction(text, self)
        if icon is not None:
            action.setIcon(icon)
        action.triggered.connect(handler)
        if shortcut:
            action.setShortcut(shortcut)
        menu.addAction(action)
        return action

    def _on_canvas_context_menu(self, global_pos) -> None:
        self.layers_panel.show_context_menu_for_selection(global_pos, show_header=True)

    def _add_toolbar_action(
        self,
        toolbar: QToolBar,
        text: str,
        tooltip: str,
        handler,
        shortcut=None,
        icon: Optional[QIcon] = None,
    ) -> QAction:
        action = QAction(text, self)
        if icon is not None:
            action.setIcon(icon)
        action.setToolTip(tooltip)
        if shortcut:
            action.setShortcut(shortcut)
        action.triggered.connect(handler)
        toolbar.addAction(action)
        return action

    def _make_new_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Page outline with folded top-right corner
        painter.drawPolygon(
            QPolygonF([
                QPointF(3.5, 2.0),
                QPointF(9.5, 2.0),
                QPointF(12.5, 5.0),
                QPointF(12.5, 14.0),
                QPointF(3.5, 14.0),
            ])
        )
        painter.drawPolyline(
            QPolygonF([QPointF(9.5, 2.0), QPointF(9.5, 5.0), QPointF(12.5, 5.0)])
        )
        # Small '+' centered inside the page
        painter.drawLine(QPointF(8.0, 7.5), QPointF(8.0, 11.5))
        painter.drawLine(QPointF(6.0, 9.5), QPointF(10.0, 9.5))
        painter.end()
        return QIcon(pixmap)

    def _make_open_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Back folder tab and body
        painter.drawPolyline(
            QPolygonF([
                QPointF(2.0, 12.5),
                QPointF(2.0, 3.5),
                QPointF(6.0, 3.5),
                QPointF(7.5, 5.2),
                QPointF(13.0, 5.2),
                QPointF(13.0, 7.2),
            ])
        )
        # Open front flap
        painter.drawPolygon(
            QPolygonF([
                QPointF(2.0, 12.5),
                QPointF(3.6, 7.2),
                QPointF(14.2, 7.2),
                QPointF(12.6, 12.5),
            ])
        )
        painter.end()
        return QIcon(pixmap)

    def _make_save_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Floppy disk outer body with chamfered top-right corner
        painter.drawPolygon(
            QPolygonF([
                QPointF(2.5, 2.5),
                QPointF(11.2, 2.5),
                QPointF(13.5, 4.8),
                QPointF(13.5, 13.5),
                QPointF(2.5, 13.5),
            ])
        )
        # Top shutter
        painter.drawRect(QRectF(5.0, 2.5, 5.0, 3.5))
        # Bottom label area
        painter.drawRect(QRectF(4.5, 8.8, 7.0, 4.7))
        painter.end()
        return QIcon(pixmap)

    def _make_live_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Clean play triangle
        painter.drawPolygon(
            QPolygonF([QPointF(4.5, 3.0), QPointF(12.8, 8.0), QPointF(4.5, 13.0)])
        )
        painter.end()
        return QIcon(pixmap)

    def _make_add_layer_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Stacked layer diamonds (top layer + lower layer edge)
        painter.drawPolygon(
            QPolygonF([QPointF(8.0, 2.0), QPointF(14.0, 5.5), QPointF(8.0, 9.0), QPointF(2.0, 5.5)])
        )
        painter.drawLine(QPointF(2.0, 9.0), QPointF(8.0, 12.5))
        painter.drawLine(QPointF(8.0, 12.5), QPointF(10.5, 11.0))
        # Small '+' badge in bottom-right
        painter.drawLine(QPointF(12.0, 9.8), QPointF(12.0, 14.8))
        painter.drawLine(QPointF(9.5, 12.3), QPointF(14.5, 12.3))
        painter.end()
        return QIcon(pixmap)

    def _make_smartwatch_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Top and bottom watch straps
        painter.drawRoundedRect(QRectF(5.5, 1.0, 5.0, 2.5), 0.6, 0.6)
        painter.drawRoundedRect(QRectF(5.5, 12.5, 5.0, 2.5), 0.6, 0.6)
        # Watch body
        painter.drawRoundedRect(QRectF(3.5, 3.5, 9.0, 9.0), 2.2, 2.2)
        # Side crown
        painter.drawLine(QPointF(13.0, 6.8), QPointF(13.0, 9.2))
        # Watch hands
        painter.drawLine(QPointF(8.0, 8.0), QPointF(8.0, 5.8))
        painter.drawLine(QPointF(8.0, 8.0), QPointF(10.0, 8.0))
        painter.end()
        return QIcon(pixmap)

    def _make_save_as_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Floppy disk body
        painter.drawPolygon(
            QPolygonF([
                QPointF(2.0, 2.5),
                QPointF(10.2, 2.5),
                QPointF(12.2, 4.5),
                QPointF(12.2, 12.8),
                QPointF(2.0, 12.8),
            ])
        )
        painter.drawRect(QRectF(4.2, 2.5, 4.5, 3.2))
        # Small pencil / edit stroke in bottom-right
        painter.setPen(QPen(QColor("#7ba3f5"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(9.5, 13.8), QPointF(14.0, 9.3))
        painter.end()
        return QIcon(pixmap)

    def _make_export_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Tray / box
        painter.drawPolyline(
            QPolygonF([QPointF(2.5, 9.5), QPointF(2.5, 13.5), QPointF(13.5, 13.5), QPointF(13.5, 9.5)])
        )
        # Upward export arrow
        painter.drawLine(QPointF(8.0, 10.2), QPointF(8.0, 2.5))
        painter.drawPolyline(QPolygonF([QPointF(5.0, 5.5), QPointF(8.0, 2.5), QPointF(11.0, 5.5)]))
        painter.end()
        return QIcon(pixmap)

    def _make_close_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Page outline with folded top-right corner (matching _make_new_icon)
        painter.drawPolygon(
            QPolygonF([
                QPointF(3.5, 2.0),
                QPointF(9.5, 2.0),
                QPointF(12.5, 5.0),
                QPointF(12.5, 14.0),
                QPointF(3.5, 14.0),
            ])
        )
        painter.drawPolyline(
            QPolygonF([QPointF(9.5, 2.0), QPointF(9.5, 5.0), QPointF(12.5, 5.0)])
        )
        # Small 'x' centered inside the page
        painter.drawLine(QPointF(6.2, 7.7), QPointF(9.8, 11.3))
        painter.drawLine(QPointF(9.8, 7.7), QPointF(6.2, 11.3))
        painter.end()
        return QIcon(pixmap)

    def _make_exit_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Door frame
        painter.drawPolyline(
            QPolygonF([QPointF(9.0, 2.5), QPointF(3.0, 2.5), QPointF(3.0, 13.5), QPointF(9.0, 13.5)])
        )
        # Outward arrow
        painter.drawLine(QPointF(6.5, 8.0), QPointF(13.5, 8.0))
        painter.drawPolyline(QPolygonF([QPointF(11.0, 5.5), QPointF(13.5, 8.0), QPointF(11.0, 10.5)]))
        painter.end()
        return QIcon(pixmap)

    def _make_undo_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Curved arrow pointing left
        painter.drawPolyline(QPolygonF([QPointF(5.8, 3.2), QPointF(2.8, 6.2), QPointF(5.8, 9.2)]))
        painter.drawLine(QPointF(3.2, 6.2), QPointF(9.2, 6.2))
        painter.drawArc(QRectF(5.5, 6.2, 7.5, 6.8), -90 * 16, 180 * 16)
        painter.drawLine(QPointF(7.0, 13.0), QPointF(9.2, 13.0))
        painter.end()
        return QIcon(pixmap)

    def _make_redo_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Curved arrow pointing right
        painter.drawPolyline(QPolygonF([QPointF(10.2, 3.2), QPointF(13.2, 6.2), QPointF(10.2, 9.2)]))
        painter.drawLine(QPointF(12.8, 6.2), QPointF(6.8, 6.2))
        painter.drawArc(QRectF(3.0, 6.2, 7.5, 6.8), 90 * 16, 180 * 16)
        painter.drawLine(QPointF(6.8, 13.0), QPointF(9.0, 13.0))
        painter.end()
        return QIcon(pixmap)

    def _make_zoom_in_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(2.2, 2.2, 8.8, 8.8))
        painter.drawLine(QPointF(9.8, 9.8), QPointF(13.8, 13.8))
        painter.drawLine(QPointF(6.6, 4.6), QPointF(6.6, 8.6))
        painter.drawLine(QPointF(4.6, 6.6), QPointF(8.6, 6.6))
        painter.end()
        return QIcon(pixmap)

    def _make_zoom_out_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(2.2, 2.2, 8.8, 8.8))
        painter.drawLine(QPointF(9.8, 9.8), QPointF(13.8, 13.8))
        painter.drawLine(QPointF(4.6, 6.6), QPointF(8.6, 6.6))
        painter.end()
        return QIcon(pixmap)

    def _make_zoom_reset_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(1.8, 3.0, 12.4, 10.0), 1.8, 1.8)
        # 1:1 bars
        painter.drawLine(QPointF(4.8, 5.5), QPointF(4.8, 10.5))
        painter.drawPoint(QPointF(8.0, 6.8))
        painter.drawPoint(QPointF(8.0, 9.2))
        painter.drawLine(QPointF(11.2, 5.5), QPointF(11.2, 10.5))
        painter.end()
        return QIcon(pixmap)

    def _make_fit_canvas_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Four corner brackets
        painter.drawPolyline(QPolygonF([QPointF(2.2, 5.5), QPointF(2.2, 2.2), QPointF(5.5, 2.2)]))
        painter.drawPolyline(QPolygonF([QPointF(10.5, 2.2), QPointF(13.8, 2.2), QPointF(13.8, 5.5)]))
        painter.drawPolyline(QPolygonF([QPointF(2.2, 10.5), QPointF(2.2, 13.8), QPointF(5.5, 13.8)]))
        painter.drawPolyline(QPolygonF([QPointF(10.5, 13.8), QPointF(13.8, 13.8), QPointF(13.8, 10.5)]))
        painter.end()
        return QIcon(pixmap)

    def _make_about_icon(self, size: int = 16) -> QIcon:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e0e0e0")
        painter.setPen(QPen(color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(2.0, 2.0, 12.0, 12.0))
        painter.drawLine(QPointF(8.0, 7.4), QPointF(8.0, 11.2))
        painter.setBrush(color)
        painter.drawEllipse(QPointF(8.0, 5.0), 0.75, 0.75)
        painter.end()
        return QIcon(pixmap)

    def _settings(self) -> QSettings:
        return QSettings("GloryDial", "GloryDialStudio")

    def _load_settings(self) -> None:
        settings = self._settings()
        geom = settings.value("geometry")
        if geom is not None:
            self.restoreGeometry(geom)
        state = settings.value("windowState")
        if state is not None:
            self.restoreState(state)
        self._last_open_dir = str(settings.value("lastOpenDir", ""))

    def _save_settings(self) -> None:
        settings = self._settings()
        settings.setValue("geometry", self.saveGeometry())
        settings.setValue("windowState", self.saveState())
        settings.setValue("lastOpenDir", self._last_open_dir)

    # ------------------------------------------------------------------
    def _update_status_label(self) -> None:
        base = (
            f"{self.project.screen_width}x{self.project.screen_height} · "
            f"Compression V{self.project.compression_version} · "
            f"{len(self.project.blocks)} block(s)"
        )
        blocks = self._selected_blocks()
        if len(blocks) == 1:
            b = blocks[0]
            base += f" · {b.name} ({b.x}, {b.y}, {b.width}x{b.height})"
        elif len(blocks) > 1:
            base += f" · {len(blocks)} blocks selected"
        self.status_label.setText(base)

    def _selected_blocks(self) -> List[Block]:
        return [
            self.project.blocks[tid]
            for tid in self._selected_type_ids
            if tid in self.project.blocks
        ]

    def _refresh_all(self, keep_selection: bool = True) -> None:
        sel = [tid for tid in self._selected_type_ids if tid in self.project.blocks] if keep_selection else []
        self._selected_type_ids = sel
        self.layers_panel.refresh(self.project, sel)
        self.canvas.load_project(self.project, self.simulation_panel.state)
        self.canvas.select_blocks(sel)
        self._show_selected_block()
        self._sync_bg_anim_timer()
        self._update_status_label()

    def _update_window_title(self, _clean: bool = True) -> None:
        name = Path(self.current_path).name if self.current_path else "Untitled"
        dirty = "*" if not self.undo_stack.isClean() else ""
        self.setWindowTitle(f"GloryDial Studio — {name}{dirty}")

    def _confirm_discard_changes(self) -> bool:
        if self.undo_stack.isClean():
            return True
        reply = QMessageBox.question(
            self,
            "Unsaved changes",
            "You have unsaved changes. Discard them and continue?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        return reply == QMessageBox.StandardButton.Discard

    def _set_selection_and_refresh(self, type_ids: Union[Optional[int], List[int]]) -> None:
        self._stop_layer_preview()
        if type_ids is None:
            self._selected_type_ids = []
        elif isinstance(type_ids, int):
            self._selected_type_ids = [type_ids]
        else:
            self._selected_type_ids = list(type_ids)
        self._refresh_all(keep_selection=bool(self._selected_type_ids))

    def _show_selected_block(self) -> None:
        blocks = self._selected_blocks()
        self.properties_panel.show_blocks(blocks)
        single = blocks[0] if len(blocks) == 1 else None
        if self._layer_play_block_id is not None and (single is None or single.type_id != self._layer_play_block_id):
            self._stop_layer_preview()
        overrides = self.simulation_panel.state.frame_overrides
        if overrides:
            keep_id = single.type_id if single is not None else None
            stale = [tid for tid in overrides if tid != keep_id]
            if stale:
                for tid in stale:
                    overrides.pop(tid, None)
                # Defer scene rebuild so we never call scene.clear()
                # synchronously inside QGraphicsScene.selectionChanged while
                # QGraphicsItem::setSelected() is still on the C++ stack.
                QTimer.singleShot(0, self._reload_canvas_preserving_selection)
        self.timeline_panel.show_block(single)
        self.properties_panel.set_selected_frames(
            self.timeline_panel.selected_indices() if single is not None else []
        )

    def _reload_canvas_preserving_selection(self) -> None:
        self.canvas.load_project(self.project, self.simulation_panel.state)
        self.canvas.select_blocks(self._selected_type_ids)

    # ---- selection sync ------------------------------------------------
    def _on_canvas_selected(self, type_ids) -> None:
        if type_ids is None:
            ids: List[int] = []
        elif isinstance(type_ids, int):
            ids = [type_ids]
        else:
            ids = list(type_ids)
        self._selected_type_ids = ids
        self.layers_panel.select_blocks(ids)
        self._show_selected_block()
        self._sync_bg_anim_timer()
        self._update_status_label()

    def _on_layers_selected(self, type_ids: Union[int, List[int]]) -> None:
        ids = [type_ids] if isinstance(type_ids, int) else list(type_ids)
        self._selected_type_ids = ids
        self.canvas.select_blocks(ids)
        self._show_selected_block()
        self._sync_bg_anim_timer()
        self._update_status_label()

    # ---- block editing ---------------------------------------------------
    def _on_block_moved(self, type_id: int, x: int, y: int) -> None:
        block = self.project.blocks.get(type_id)
        if block is None or block.locked or (block.x, block.y) == (x, y):
            return
        self.undo_stack.push(
            MoveBlockCommand(self.project, type_id, (block.x, block.y), (x, y), self._refresh_all)
        )

    def _on_blocks_moved(self, moves: List[Tuple[int, int, int]]) -> None:
        if len(moves) == 1:
            tid, x, y = moves[0]
            self._on_block_moved(tid, x, y)
            return
        changes = []
        for tid, x, y in moves:
            block = self.project.blocks.get(tid)
            if block is not None and not block.locked and (block.x, block.y) != (x, y):
                changes.append((tid, (block.x, block.y), (x, y)))
        if not changes:
            return
        self.undo_stack.push(MoveBlocksCommand(self.project, changes, self._refresh_all))

    def _on_property_changed(self, type_id: int, field: str, value) -> None:
        block = self.project.blocks.get(type_id)
        if block is None:
            return
        if block.locked and field not in ("visible", "locked"):
            self._refresh_all()
            return
        old_val = getattr(block, field)
        if old_val == value:
            return
        self.undo_stack.push(
            SetPropertyCommand(self.project, type_id, field, old_val, value, self._refresh_all)
        )
        if field == "animation_speed" and self._layer_play_timer.isActive() and self._layer_play_block_id == type_id:
            self._update_layer_play_interval(block)

    def _on_properties_changed(self, type_ids: List[int], field: str, value) -> None:
        changes = []
        for tid in type_ids:
            block = self.project.blocks.get(tid)
            if block is None:
                continue
            if block.locked and field not in ("visible", "locked"):
                continue
            old_val = getattr(block, field)
            if old_val != value:
                changes.append((tid, old_val, value))
        if not changes:
            return
        self.undo_stack.push(SetBlocksPropertyCommand(self.project, field, changes, self._refresh_all))

    def _on_visibility_toggled(self, type_id: int, visible: bool) -> None:
        block = self.project.blocks.get(type_id)
        if block is None or block.visible == visible:
            return
        self.undo_stack.push(
            ToggleVisibilityCommand(self.project, type_id, block.visible, visible, self._refresh_all)
        )

    def _on_visibility_many_toggled(self, type_ids: List[int], visible: bool) -> None:
        self._on_properties_changed(type_ids, "visible", visible)

    def _on_lock_toggled(self, type_id: int, locked: bool) -> None:
        block = self.project.blocks.get(type_id)
        if block is None or block.locked == locked:
            return
        self.undo_stack.push(
            ToggleLockCommand(self.project, type_id, block.locked, locked, self._refresh_all)
        )

    def _on_lock_many_toggled(self, type_ids: List[int], locked: bool) -> None:
        self._on_properties_changed(type_ids, "locked", locked)

    def _on_solo_block(self, type_id: int) -> None:
        changes = []
        for tid, block in self.project.blocks.items():
            target_vis = tid == type_id
            if block.visible != target_vis:
                changes.append((tid, block.visible, target_vis))
        if changes:
            self.undo_stack.push(SetBlocksPropertyCommand(self.project, "visible", changes, self._refresh_all))

    def _on_show_all_blocks(self) -> None:
        self._on_properties_changed(list(self.project.blocks.keys()), "visible", True)

    def _on_hide_all_blocks(self) -> None:
        self._on_properties_changed(list(self.project.blocks.keys()), "visible", False)

    def _on_unlock_all_blocks(self) -> None:
        self._on_properties_changed(list(self.project.blocks.keys()), "locked", False)

    def _on_delete_block(self, type_id: int) -> None:
        block = self.project.blocks.get(type_id)
        if block is None or block.locked:
            return
        self.undo_stack.push(
            DeleteBlockCommand(self.project, block, self._set_selection_and_refresh)
        )

    def _on_delete_blocks(self, type_ids: List[int]) -> None:
        blocks = [
            self.project.blocks[tid]
            for tid in type_ids
            if tid in self.project.blocks and not self.project.blocks[tid].locked
        ]
        if not blocks:
            return
        if len(blocks) == 1:
            self._on_delete_block(blocks[0].type_id)
            return
        self.undo_stack.push(
            DeleteBlocksCommand(self.project, blocks, self._set_selection_and_refresh)
        )

    def _align_selected(self, mode: str) -> None:
        blocks = [
            b for b in self._selected_blocks()
            if b.type_id != block_schema.BACKGROUND_ID and not b.locked
        ]
        if not blocks:
            return
        if len(blocks) == 1:
            ref_left, ref_top = 0, 0
            ref_right, ref_bottom = self.project.screen_width, self.project.screen_height
        else:
            target = self.properties_panel.align_target()
            if target == "canvas":
                ref_left, ref_top = 0, 0
                ref_right, ref_bottom = self.project.screen_width, self.project.screen_height
            elif target == "key":
                key = blocks[0]
                ref_left, ref_top = key.x, key.y
                ref_right, ref_bottom = key.x + key.width, key.y + key.height
            else:
                ref_left = min(b.x for b in blocks)
                ref_top = min(b.y for b in blocks)
                ref_right = max(b.x + b.width for b in blocks)
                ref_bottom = max(b.y + b.height for b in blocks)
        ref_cx = (ref_left + ref_right) / 2.0
        ref_cy = (ref_top + ref_bottom) / 2.0

        changes = []
        for b in blocks:
            nx, ny = b.x, b.y
            if mode == "left":
                nx = int(ref_left)
            elif mode == "center_h":
                nx = int(round(ref_cx - b.width / 2.0))
            elif mode == "right":
                nx = int(ref_right - b.width)
            elif mode == "top":
                ny = int(ref_top)
            elif mode == "center_v":
                ny = int(round(ref_cy - b.height / 2.0))
            elif mode == "bottom":
                ny = int(ref_bottom - b.height)
            if (nx, ny) != (b.x, b.y):
                changes.append((b.type_id, (b.x, b.y), (nx, ny)))
        if changes:
            self.undo_stack.push(
                MoveBlocksCommand(self.project, changes, self._refresh_all, text=f"Align {mode}")
            )

    def _on_add_block(self) -> None:
        dlg = AddBlockDialog(self.project, self)
        if dlg.exec() and dlg.chosen_type_id is not None:
            self.undo_stack.push(
                AddBlockCommand(self.project, dlg.chosen_type_id, self._set_selection_and_refresh)
            )

    def _on_duplicate_block(self, source_type_id: int) -> None:
        src = self.project.blocks.get(source_type_id)
        if src is None:
            return
        dlg = AddBlockDialog(self.project, self)
        dlg.setWindowTitle(f"Duplicate '{src.name}' as...")
        if dlg.exec() and dlg.chosen_type_id is not None:
            self.undo_stack.push(
                DuplicateBlockCommand(
                    self.project,
                    src,
                    dlg.chosen_type_id,
                    self._set_selection_and_refresh,
                )
            )

    def _on_duplicate_frames_from(self, target_type_id: int) -> None:
        target = self.project.blocks.get(target_type_id)
        if target is None:
            return
        candidates = [
            b for b in self.project.blocks.values()
            if b.type_id != target_type_id and b.frames
        ]
        if not candidates:
            QMessageBox.information(self, "No source blocks", "No other blocks have frames to copy.")
            return
        labels = [f"{b.name} (ID {b.type_id}, {len(b.frames)} frame(s))" for b in candidates]
        chosen, ok = QInputDialog.getItem(
            self, "Duplicate frames from...", "Source block:", labels, 0, False
        )
        if not ok or not chosen:
            return
        src = candidates[labels.index(chosen)]
        old_frames = list(target.frames)
        new_frames = [Frame(f.image.copy()) for f in src.frames]
        self.undo_stack.push(
            ReplaceFramesCommand(
                self.project,
                target_type_id,
                old_frames,
                new_frames,
                f"Duplicate frames from {src.name}",
                self._refresh_all,
            )
        )

    # ---- frame editing ---------------------------------------------------
    def _current_block(self) -> Optional[Block]:
        return self.project.blocks.get(self._selected_type_id) if self._selected_type_id else None

    def _on_frame_import(self, path: str) -> None:
        block = self._current_block()
        if block is None:
            return
        try:
            with Image.open(path) as img:
                frames = [
                    Frame(frame.convert("RGBA").copy())
                    for frame in ImageSequence.Iterator(img)
                ]
        except Exception as e:
            QMessageBox.warning(self, "Could not open image", str(e))
            return
        old_frames = list(block.frames)
        new_frames = old_frames + frames
        self.undo_stack.push(
            ReplaceFramesCommand(self.project, block.type_id, old_frames, new_frames, "Import frame(s)", self._refresh_all)
        )

    def _on_frame_replace(self, index: int, path: str) -> None:
        block = self._current_block()
        if block is None or not (0 <= index < len(block.frames)):
            return
        try:
            image = Image.open(path).convert("RGBA")
        except Exception as e:
            QMessageBox.warning(self, "Could not open image", str(e))
            return
        old_frames = list(block.frames)
        new_frames = list(block.frames)
        new_frames[index] = Frame(image)
        self.undo_stack.push(
            ReplaceFramesCommand(self.project, block.type_id, old_frames, new_frames, "Replace frame", self._refresh_all)
        )

    def _on_frame_selected(self, index: int) -> None:
        block = self._current_block()
        if block is None or self.simulation_panel.state.is_live:
            return
        if index < 0:
            self.simulation_panel.state.frame_overrides.pop(block.type_id, None)
        elif 0 <= index < len(block.frames):
            self.simulation_panel.state.frame_overrides[block.type_id] = index
        else:
            return
        self.canvas.load_project(self.project, self.simulation_panel.state)
        self.canvas.select_blocks(self._selected_type_ids)

    def _on_frames_selected(self, indices: List[int]) -> None:
        self.properties_panel.set_selected_frames(indices)

    def _on_frame_text_style_changed(
        self, type_id: int, indices: List[int], field: str, value
    ) -> None:
        block = self.project.blocks.get(type_id)
        if block is None or block.text_config is None:
            return
        valid = [i for i in indices if 0 <= i < len(block.text_config.frame_texts)]
        if not valid:
            return
        new_cfg = block.text_config.copy()
        n = len(new_cfg.frame_texts)
        if field == "color":
            while len(new_cfg.frame_colors) < n:
                new_cfg.frame_colors.append(None)
            color_str = str(value)
            for i in valid:
                new_cfg.frame_colors[i] = color_str
            label = "Change frame text color"
        elif field == "font_size":
            while len(new_cfg.frame_sizes) < n:
                new_cfg.frame_sizes.append(None)
            size_int = max(1, int(value))
            for i in valid:
                new_cfg.frame_sizes[i] = size_int
            label = "Change frame text size"
        else:
            return
        change = self._build_text_change_tuple(block, new_cfg)
        self.undo_stack.push(
            SetTextConfigCommand(self.project, [change], label, self._refresh_all)
        )

    def _on_frame_duplicate(self, index: int) -> None:
        self._on_frames_duplicate([index])

    def _on_frames_duplicate(self, indices: List[int]) -> None:
        block = self._current_block()
        if block is None:
            return
        valid = sorted({i for i in indices if 0 <= i < len(block.frames)})
        if not valid:
            return
        old_frames = list(block.frames)
        new_frames = list(block.frames)
        old_texts = list(block.text_config.frame_texts) if block.text_config is not None else None
        new_texts = list(old_texts) if old_texts is not None else None
        offset = 0
        for idx in valid:
            insert_at = idx + 1 + offset
            new_frames.insert(insert_at, Frame(old_frames[idx].image.copy()))
            if new_texts is not None and idx < len(old_texts):
                new_texts.insert(insert_at, old_texts[idx])
            offset += 1
        label = "Duplicate frame" if len(valid) == 1 else f"Duplicate {len(valid)} frames"
        self.undo_stack.push(
            ReplaceFramesCommand(
                self.project,
                block.type_id,
                old_frames,
                new_frames,
                label,
                self._refresh_all,
                old_frame_texts=old_texts,
                new_frame_texts=new_texts,
            )
        )

    def _on_frame_delete(self, index: int) -> None:
        self._on_frames_delete([index])

    def _on_frames_delete(self, indices: List[int]) -> None:
        block = self._current_block()
        if block is None:
            return
        valid = sorted({i for i in indices if 0 <= i < len(block.frames)})
        if not valid:
            return
        old_frames = list(block.frames)
        valid_set = set(valid)
        new_frames = [f for i, f in enumerate(old_frames) if i not in valid_set]
        old_texts = list(block.text_config.frame_texts) if block.text_config is not None else None
        new_texts = (
            [t for i, t in enumerate(old_texts) if i not in valid_set]
            if old_texts is not None
            else None
        )
        label = "Delete frame" if len(valid) == 1 else f"Delete {len(valid)} frames"
        self.undo_stack.push(
            ReplaceFramesCommand(
                self.project,
                block.type_id,
                old_frames,
                new_frames,
                label,
                self._refresh_all,
                old_frame_texts=old_texts,
                new_frame_texts=new_texts,
            )
        )

    def _on_frame_move(self, src: int, dst: int) -> None:
        block = self._current_block()
        if block is None or not (0 <= src < len(block.frames)):
            return
        target = dst if dst <= src else dst + 1
        self._on_frames_reorder([src], target)

    def _on_frames_reorder(self, indices: List[int], target: int) -> None:
        block = self._current_block()
        if block is None:
            return
        valid = sorted({i for i in indices if 0 <= i < len(block.frames)})
        if not valid:
            return
        target = max(0, min(target, len(block.frames)))
        valid_set = set(valid)
        insert_at = target - sum(1 for i in valid if i < target)

        old_frames = list(block.frames)
        moved_frames = [old_frames[i] for i in valid]
        remaining_frames = [f for i, f in enumerate(old_frames) if i not in valid_set]
        new_frames = remaining_frames[:insert_at] + moved_frames + remaining_frames[insert_at:]
        if new_frames == old_frames:
            return

        old_texts = list(block.text_config.frame_texts) if block.text_config is not None else None
        new_texts = None
        if old_texts is not None and len(old_texts) == len(old_frames):
            moved_texts = [old_texts[i] for i in valid]
            remaining_texts = [t for i, t in enumerate(old_texts) if i not in valid_set]
            new_texts = remaining_texts[:insert_at] + moved_texts + remaining_texts[insert_at:]

        label = "Reorder frame" if len(valid) == 1 else f"Reorder {len(valid)} frames"
        self.undo_stack.push(
            ReplaceFramesCommand(
                self.project,
                block.type_id,
                old_frames,
                new_frames,
                label,
                self._refresh_all,
                old_frame_texts=old_texts,
                new_frame_texts=new_texts,
            )
        )

    def _on_frame_export(self, index: int, path: str) -> None:
        block = self._current_block()
        if block is None or not (0 <= index < len(block.frames)):
            return
        block.frames[index].image.save(path)

    def _build_text_change_tuple(self, block: Block, new_cfg: TextLayerConfig):
        was_enabled = block.text_config is not None and block.text_config.enabled
        old_cfg = block.text_config.copy() if block.text_config is not None else None
        old_frames = list(block.frames)
        old_bit = block.black_is_transparent
        old_offset = block.digit_glyph_offset

        cfg_copy = new_cfg.copy()
        new_frames = list(old_frames)
        new_bit = old_bit
        new_offset = old_offset
        old_has_bg = bool(old_cfg and old_cfg.bg_color)
        new_has_bg = bool(cfg_copy.bg_color)
        use_black_bg = self.project.compression_version in (1, 2) and not new_has_bg
        if cfg_copy.enabled and cfg_copy.frame_texts:
            new_frames = render_text_frames(cfg_copy, opaque_black_bg=use_black_bg)
            if new_has_bg != old_has_bg:
                new_bit = not new_has_bg
            elif use_black_bg:
                new_bit = True
            if (
                not was_enabled
                and new_offset == 0
                and "0" in cfg_copy.frame_texts
                and block_schema.compound_digit_count(block.name) is not None
            ):
                new_offset = cfg_copy.frame_texts.index("0")
        return (
            block.type_id,
            old_cfg,
            old_frames,
            old_bit,
            old_offset,
            cfg_copy,
            new_frames,
            new_bit,
            new_offset,
        )

    def _on_text_config_changed(self, type_id: int, config: TextLayerConfig) -> None:
        block = self.project.blocks.get(type_id)
        if block is None:
            return
        change = self._build_text_change_tuple(block, config)
        self.undo_stack.push(
            SetTextConfigCommand(self.project, [change], "Change text settings", self._refresh_all)
        )

    def _on_text_field_changed(self, type_ids: List[int], field: str, value) -> None:
        changes = []
        for tid in type_ids:
            block = self.project.blocks.get(tid)
            if block is None:
                continue
            if block.text_config is not None:
                cfg = block.text_config.copy()
            else:
                texts = default_frame_texts(block.name) or [""]
                cfg = TextLayerConfig(
                    enabled=False,
                    font_source=self.properties_panel._last_font_source,
                    font_file=self.properties_panel._last_font_file,
                    font_family=self.properties_panel._last_font_family,
                    font_size=self.properties_panel._last_font_size,
                    color=self.properties_panel._last_text_color,
                    antialias=self.properties_panel._last_text_antialias,
                    auto_size=True,
                    tight_bounds=self.properties_panel._last_text_tight_bounds,
                    h_align=self.properties_panel._last_text_h_align,
                    v_align=self.properties_panel._last_text_v_align,
                    width=max(1, block.width or 40),
                    height=max(1, block.height or 40),
                    frame_texts=list(texts),
                )
            if field == "enabled":
                cfg.enabled = bool(value)
            elif field == "font_system":
                cfg.font_source = "system"
                cfg.font_family = str(value)
                cfg.font_file = ""
            elif field == "font_folder":
                cfg.font_source = "folder"
                cfg.font_family = str(value[0])
                cfg.font_file = str(value[1])
            elif field == "font_source":
                cfg.font_source = str(value)
            elif field == "font_size":
                cfg.font_size = int(value)
            elif field == "color":
                cfg.color = str(value)
            elif field == "bg_color":
                cfg.bg_color = str(value) if value else None
            elif field == "antialias":
                cfg.antialias = bool(value)
            elif field == "auto_size":
                cfg.auto_size = bool(value)
            elif field == "tight_bounds":
                cfg.tight_bounds = bool(value)
            elif field == "h_align":
                cfg.h_align = str(value)
            elif field == "v_align":
                cfg.v_align = str(value)
            elif field == "width":
                cfg.width = int(value)
                cfg.auto_size = False
            elif field == "height":
                cfg.height = int(value)
                cfg.auto_size = False
            changes.append(self._build_text_change_tuple(block, cfg))
        if changes:
            self.undo_stack.push(
                SetTextConfigCommand(
                    self.project,
                    changes,
                    f"Change text {field} ({len(changes)} blocks)",
                    self._refresh_all,
                )
            )

    def _on_frame_text_changed(self, index: int, text: str) -> None:
        block = self._current_block()
        if block is None or block.text_config is None:
            return
        if not (0 <= index < len(block.text_config.frame_texts)):
            return
        if block.text_config.frame_texts[index] == text:
            return
        new_cfg = block.text_config.copy()
        new_cfg.frame_texts[index] = text
        change = self._build_text_change_tuple(block, new_cfg)
        self.undo_stack.push(
            SetTextConfigCommand(self.project, [change], "Edit frame text", self._refresh_all)
        )

    # ---- per-layer frame playback (non-live mode) -------------------------
    def _update_layer_play_interval(self, block: Block) -> None:
        fps = animation_speed_to_fps(block.animation_speed)
        if fps <= 0:
            fps = 1.0
        interval = max(16, int(round(1000.0 / fps)))
        self._layer_play_timer.setInterval(interval)

    def _on_frame_play_toggled(self, playing: bool) -> None:
        if not playing:
            self._stop_layer_preview()
            return
        block = self._current_block()
        if block is None or len(block.frames) <= 1 or self.simulation_panel.state.is_live:
            self.timeline_panel.set_playing(False)
            return
        self._layer_play_block_id = block.type_id
        sim = self.simulation_panel.state
        if block.type_id not in sim.frame_overrides:
            sim.frame_overrides[block.type_id] = 0
        self._update_layer_play_interval(block)
        self._layer_play_timer.start()

    def _stop_layer_preview(self) -> None:
        if self._layer_play_timer.isActive():
            self._layer_play_timer.stop()
        self._layer_play_block_id = None
        self.timeline_panel.set_playing(False)

    def _tick_layer_preview(self) -> None:
        if self.simulation_panel.state.is_live or self._layer_play_block_id is None:
            self._stop_layer_preview()
            return
        block = self.project.blocks.get(self._layer_play_block_id)
        if block is None or len(block.frames) <= 1:
            self._stop_layer_preview()
            return
        sim = self.simulation_panel.state
        cur = sim.frame_overrides.get(block.type_id, 0)
        sim.frame_overrides[block.type_id] = (cur + 1) % len(block.frames)
        self.canvas.load_project(self.project, sim)
        self.canvas.select_blocks(self._selected_type_ids)

    # ---- simulation -------------------------------------------------------
    def _on_sim_changed(self, sim: SimState) -> None:
        if sim.is_live:
            self._stop_layer_preview()
            sim.frame_overrides.clear()
        self.live_action.blockSignals(True)
        self.live_action.setChecked(sim.is_live)
        self.live_action.blockSignals(False)
        self.timeline_panel.set_live_mode(sim.is_live)
        self._sync_bg_anim_timer()
        self.canvas.load_project(self.project, sim)
        self.canvas.select_blocks(self._selected_type_ids)

    def _sync_bg_anim_timer(self) -> None:
        sim = self.simulation_panel.state
        blocks_by_name = {b.name: b for b in self.project.blocks.values()}
        for name in ("Background", "Animation"):
            block = blocks_by_name.get(name)
            should_animate = (
                sim.is_live
                and block is not None
                and block.visible
                and block.images_count > 1
                and block.animation_speed > 0
            )
            timer = self._anim_timers.get(name)
            if should_animate:
                fps = animation_speed_to_fps(block.animation_speed)
                interval = max(16, int(round(1000.0 / fps))) if fps > 0 else 1000
                if timer is None:
                    timer = QTimer(self)
                    timer.timeout.connect(lambda n=name: self._tick_block_animation(n))
                    self._anim_timers[name] = timer
                if not timer.isActive():
                    sim.anim_frames[name] = 0
                    timer.setInterval(interval)
                    timer.start()
                elif timer.interval() != interval:
                    timer.setInterval(interval)
            else:
                if timer is not None and timer.isActive():
                    timer.stop()
                sim.anim_frames.pop(name, None)

    def _tick_block_animation(self, block_name: str) -> None:
        sim = self.simulation_panel.state
        block = next((b for b in self.project.blocks.values() if b.name == block_name), None)
        if block is None or block.images_count <= 1:
            return
        sim.anim_frames[block_name] = (sim.anim_frames.get(block_name, 0) + 1) % block.images_count
        self.canvas.load_project(self.project, sim)

    def _tick_bg_animation(self) -> None:
        sim = self.simulation_panel.state
        if self._bg_anim_start is None:
            self._bg_anim_start = time.monotonic()
        sim.anim_elapsed_ms = int((time.monotonic() - self._bg_anim_start) * 1000)
        self.canvas.load_project(self.project, sim)

    # ---- file operations ----------------------------------------------------
    def _refresh_folder_fonts(self) -> None:
        if self.current_path:
            entries = folder_font_manager.load_folder(Path(self.current_path).parent)
            self.properties_panel.set_folder_fonts(entries, has_folder=True)
        else:
            folder_font_manager.unload()
            self.properties_panel.set_folder_fonts([], has_folder=False)

    def _on_new(self) -> None:
        if not self._confirm_discard_changes():
            return
        dlg = NewProjectDialog(self.device_db, self)
        if not dlg.exec():
            return
        device = dlg.result_device
        self.project = Project(
            header=ProjectHeader(),
            device_name=device.name,
            screen_width=device.width,
            screen_height=device.height,
            compression_version=dlg.result_version,
        )
        self.current_path = None
        self._selected_type_id = None
        self.undo_stack.clear()
        self.undo_stack.setClean()
        self._refresh_folder_fonts()
        self._refresh_all()
        self._update_window_title()

    def _on_close(self) -> None:
        if not self._confirm_discard_changes():
            return
        self.project = self._make_blank_project()
        self.current_path = None
        self._selected_type_ids = []
        self.undo_stack.clear()
        self.undo_stack.setClean()
        self._refresh_folder_fonts()
        self._refresh_all()
        self._update_window_title()

    def _on_open(self) -> None:
        if not self._confirm_discard_changes():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open Clock Face", self._last_open_dir, "UTE Watch Face (*.bin)")
        if not path:
            return
        self._open_path(path)

    def _open_path(self, path: str) -> None:
        try:
            project, report = reader.read_bin(path)
        except Exception as e:
            QMessageBox.critical(self, "Could not open file", str(e))
            return
        try:
            sidecar.load_sidecar(project, path)
        except Exception as e:
            QMessageBox.warning(self, "Sidecar JSON warning", f"Could not load sidecar JSON:\n{e}")
        if report.errors:
            QMessageBox.critical(self, "File has problems", "\n".join(report.errors))
        if report.warnings:
            QMessageBox.warning(self, "Opened with warnings", "\n".join(report.warnings))
        self.project = project
        self.current_path = path
        self._last_open_dir = str(Path(path).parent)
        self._selected_type_id = None
        self.undo_stack.clear()
        self.undo_stack.setClean()
        self._refresh_folder_fonts()
        self._refresh_all()
        self._update_window_title()

    def _on_save(self) -> None:
        if self.current_path is None:
            self._on_save_as()
            return
        self._write_to(self.current_path)

    def _on_save_as(self) -> None:
        default_path = self.current_path or str(Path(self._last_open_dir) / "clockface.bin") if self._last_open_dir else "clockface.bin"
        path, _ = QFileDialog.getSaveFileName(self, "Save Clock Face", default_path, "UTE Watch Face (*.bin)")
        if not path:
            return
        self._write_to(path)

    def _write_to(self, path: str) -> None:
        if not Path(path).suffix:
            path = f"{path}.bin"
        try:
            writer.write_bin(self.project, path, self.project.compression_version)
        except ValidationError as e:
            QMessageBox.critical(self, "Cannot save", str(e))
            return
        except Exception as e:
            QMessageBox.critical(self, "Cannot save", f"Failed to save watch face:\n{e}")
            return
        try:
            json_path = sidecar.save_sidecar(self.project, path)
        except Exception as e:
            QMessageBox.warning(self, "Sidecar JSON warning", f"Saved .bin, but could not save sidecar JSON:\n{e}")
            json_path = None
        self.current_path = path
        self._last_open_dir = str(Path(path).parent)
        self.undo_stack.setClean()
        self._refresh_folder_fonts()
        self._update_window_title()
        msg = f"Saved {path} and {json_path.name}" if json_path else f"Saved {path}"
        self.status.showMessage(msg, 4000)

    def _dropped_bin_path(self, event) -> Optional[str]:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and url.toLocalFile().lower().endswith(".bin"):
                    return url.toLocalFile()
        return None

    def dragEnterEvent(self, event) -> None:
        if self._dropped_bin_path(event) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        path = self._dropped_bin_path(event)
        if path is None:
            event.ignore()
            return
        if self._confirm_discard_changes():
            self._open_path(path)
        event.acceptProposedAction()

    def closeEvent(self, event) -> None:
        if self._confirm_discard_changes():
            self._save_settings()
            event.accept()
        else:
            event.ignore()

    def _on_export_preview(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export Preview", "preview.png", "PNG (*.png)")
        if not path:
            return
        if not Path(path).suffix:
            path = f"{path}.png"
        from ..rendering.renderer import render

        image = render(self.project, self.simulation_panel.state)
        try:
            image.save(path)
        except Exception as e:
            QMessageBox.critical(self, "Export failed", f"Could not save preview image:\n{e}")
            return

        preview = self.project.blocks.get(block_schema.PREVIEW_ID)
        if preview is not None:
            old_frames = list(preview.frames)
            new_frames = [Frame(image.copy())]
            self.undo_stack.push(
                ReplaceFramesCommand(
                    self.project,
                    preview.type_id,
                    old_frames,
                    new_frames,
                    "Update Preview frame",
                    self._refresh_all,
                )
            )

    def _on_device_manager(self) -> None:
        dlg = DeviceManagerDialog(self.device_db, self)
        if dlg.exec() and dlg.selected_device is not None:
            dev = dlg.selected_device
            self.project.device_name = dev.name
            self.project.screen_width = dev.width
            self.project.screen_height = dev.height
            self._refresh_all()

    def _on_about(self) -> None:
        QMessageBox.information(
            self,
            "About GloryDial Studio",
            "GloryDial Studio\n\n"
            "Open-source watch face editor for UTE/GloryFit-compatible .bin watch faces, with support for multiple devices and compression versions. "
            "Supported Compression Versions: 1, 2, 3, 4.",
        )


def apply_theme(app) -> None:
    app.setStyleSheet(DARK_QSS)
