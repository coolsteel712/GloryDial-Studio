"""Default frame text definitions and font-to-Frame renderer for non-graphic layers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import zipfile

from PIL import Image
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QImage, QPainter

from ..model.block import Frame, TextLayerConfig

FONT_EXTENSIONS = frozenset({
    ".ttf", ".otf", ".ttc", ".otc",
    ".woff", ".woff2",
    ".pfa", ".pfb", ".bdf", ".pcf",
})


@dataclass(frozen=True)
class FolderFontEntry:
    """A font discovered in the current .bin's folder (or a 1-level subfolder / zip)."""

    family: str
    source_label: str  # e.g. "MyFont.ttf", "fonts/MyFont.otf", "pack.zip::MyFont.ttf"

    @property
    def display_name(self) -> str:
        return f"{self.family} ({self.source_label})"


def _iter_folder_files_one_level(folder: Path) -> List[Path]:
    """Return files in ``folder`` and its immediate subdirectories (1 level deep)."""
    files: List[Path] = []
    if not folder.is_dir():
        return files
    try:
        top_entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return files
    for entry in top_entries:
        if entry.name.startswith("."):
            continue
        if entry.is_file():
            files.append(entry)
        elif entry.is_dir():
            try:
                sub_entries = sorted(entry.iterdir(), key=lambda p: p.name.lower())
            except OSError:
                continue
            for sub in sub_entries:
                if sub.name.startswith("."):
                    continue
                if sub.is_file():
                    files.append(sub)
    return files


class FolderFontManager:
    """Loads/unloads custom fonts from the active .bin's folder into QFontDatabase."""

    def __init__(self) -> None:
        self._font_ids: List[int] = []
        self._folder: Optional[Path] = None
        self._entries: List[FolderFontEntry] = []

    @property
    def folder(self) -> Optional[Path]:
        return self._folder

    @property
    def entries(self) -> List[FolderFontEntry]:
        return list(self._entries)

    def unload(self) -> None:
        for fid in self._font_ids:
            QFontDatabase.removeApplicationFont(fid)
        self._font_ids.clear()
        self._entries.clear()
        self._folder = None

    def reload(self) -> List[FolderFontEntry]:
        return self.load_folder(self._folder)

    def load_folder(self, folder: Optional[Path | str]) -> List[FolderFontEntry]:
        self.unload()
        if folder is None:
            return []
        root = Path(folder)
        if not root.is_dir():
            return []
        self._folder = root

        seen: set[Tuple[str, str]] = set()
        entries: List[FolderFontEntry] = []

        for path in _iter_folder_files_one_level(root):
            suffix = path.suffix.lower()
            rel = path.relative_to(root).as_posix()
            if suffix in FONT_EXTENSIONS:
                fid = QFontDatabase.addApplicationFont(str(path))
                if fid != -1:
                    self._font_ids.append(fid)
                    for fam in QFontDatabase.applicationFontFamilies(fid):
                        key = (fam, rel)
                        if key not in seen:
                            seen.add(key)
                            entries.append(FolderFontEntry(family=fam, source_label=rel))
            elif suffix == ".zip":
                self._load_zip_fonts(path, rel, seen, entries)

        entries.sort(key=lambda e: (e.family.lower(), e.source_label.lower()))
        self._entries = entries
        return list(self._entries)

    def _load_zip_fonts(
        self,
        zip_path: Path,
        rel_zip: str,
        seen: set[Tuple[str, str]],
        entries: List[FolderFontEntry],
    ) -> None:
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    inner_name = info.filename
                    if inner_name.startswith("__MACOSX/") or Path(inner_name).name.startswith("."):
                        continue
                    if Path(inner_name).suffix.lower() not in FONT_EXTENSIONS:
                        continue
                    try:
                        data = zf.read(info)
                    except Exception:
                        continue
                    fid = QFontDatabase.addApplicationFontFromData(data)
                    if fid != -1:
                        self._font_ids.append(fid)
                        label = f"{rel_zip}::{inner_name}"
                        for fam in QFontDatabase.applicationFontFamilies(fid):
                            key = (fam, label)
                            if key not in seen:
                                seen.add(key)
                                entries.append(FolderFontEntry(family=fam, source_label=label))
        except (zipfile.BadZipFile, OSError):
            return


folder_font_manager = FolderFontManager()

_DIGITS: List[str] = ["-", ".", "/", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", ":"]

_DEFAULT_TEXTS: Dict[str, List[str]] = {
    "MonthsNames": [
        "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
        "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
    ],
    "DaysOfWeek": ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"],
    "AmPmText": ["AM", "PM"],
    "CelsiusFahrenheitText": ["°C", "°F"],
    "KmMiText": ["km", "mi"],
    "TimeDelimiter": [":"],
    "DateDelimiter": ["/"],
    "YearDelimiter": ["/"],
    "KilometresDelimiter": ["."],
    "BpmText": ["bpm"],
    "StepsText": ["steps"],
    "CaloriesText": ["kcal"],
    "Percent": ["%"],
}


def default_frame_texts(block_name: str) -> Optional[List[str]]:
    """Return the default frame text list for a non-graphic block, or None."""
    if block_name in _DEFAULT_TEXTS:
        return list(_DEFAULT_TEXTS[block_name])
    if block_name.endswith("Digits"):
        return list(_DIGITS)
    return None


def supports_text_rendering(block_name: str) -> bool:
    return default_frame_texts(block_name) is not None


def _qimage_to_pil_rgba(qimg: QImage) -> Image.Image:
    qimg = qimg.convertToFormat(QImage.Format.Format_RGBA8888)
    ptr = qimg.bits()
    ptr.setsize(qimg.sizeInBytes())
    return Image.frombytes(
        "RGBA",
        (qimg.width(), qimg.height()),
        bytes(ptr),
        "raw",
        "RGBA",
    ).copy()


def _qt_alignment(h_align: str, v_align: str) -> Qt.AlignmentFlag:
    h_map = {
        "left": Qt.AlignmentFlag.AlignLeft,
        "center": Qt.AlignmentFlag.AlignHCenter,
        "right": Qt.AlignmentFlag.AlignRight,
        "justify": Qt.AlignmentFlag.AlignJustify,
    }
    v_map = {
        "top": Qt.AlignmentFlag.AlignTop,
        "middle": Qt.AlignmentFlag.AlignVCenter,
        "bottom": Qt.AlignmentFlag.AlignBottom,
    }
    return h_map.get(h_align, Qt.AlignmentFlag.AlignHCenter) | v_map.get(v_align, Qt.AlignmentFlag.AlignVCenter)


def _align_offset(container_w: int, container_h: int, item_w: int, item_h: int, h_align: str, v_align: str) -> Tuple[int, int]:
    if h_align == "left" or h_align == "justify":
        x = 0
    elif h_align == "right":
        x = container_w - item_w
    else:
        x = (container_w - item_w) // 2

    if v_align == "top":
        y = 0
    elif v_align == "bottom":
        y = container_h - item_h
    else:
        y = (container_h - item_h) // 2
    return x, y


def render_text_frames(
    config: TextLayerConfig,
    *,
    opaque_black_bg: bool = False,
) -> List[Frame]:
    """Render every entry in ``config.frame_texts`` at a single uniform layer size.

    When ``config.auto_size`` is True, all frames are padded to the widest and
    tallest rendered text in the layer so digits/labels align evenly.
    When ``config.tight_bounds`` is True, the font's full line height is ignored
    and each glyph is cropped to its actual rendered pixel bounds before being
    aligned inside the target frame dimensions.
    """
    texts = config.frame_texts
    if not texts:
        return []

    def _make_font(pixel_size: int) -> QFont:
        f = QFont(config.font_family)
        f.setPixelSize(max(1, int(pixel_size)))
        if not config.antialias:
            f.setStyleStrategy(QFont.StyleStrategy.NoAntialias)
        return f

    def _make_color(hex_color: str) -> QColor:
        c = QColor(hex_color)
        return c if c.isValid() else QColor("#FFFFFF")

    h_align = (config.h_align or "center").lower()
    v_align = (config.v_align or "middle").lower()
    custom_bg_qcolor: Optional[QColor] = None
    if config.bg_color:
        c = QColor(config.bg_color)
        if c.isValid():
            custom_bg_qcolor = c
    if custom_bg_qcolor is not None:
        bg_color = (custom_bg_qcolor.red(), custom_bg_qcolor.green(), custom_bg_qcolor.blue(), 255)
    else:
        bg_color = (0, 0, 0, 255) if opaque_black_bg else (0, 0, 0, 0)

    if config.tight_bounds:
        cropped: List[Optional[Image.Image]] = []
        max_w = 1
        max_h = 1
        for i, text in enumerate(texts):
            frame_size = config.effective_size(i)
            font = _make_font(frame_size)
            metrics = QFontMetrics(font)
            color = _make_color(config.effective_color(i))
            rect = metrics.boundingRect(text)
            pad = max(4, int(frame_size) // 4)
            scratch_w = max(1, max(rect.width(), metrics.horizontalAdvance(text)) + pad * 2)
            scratch_h = max(1, max(rect.height(), metrics.height()) + pad * 2)
            qimg = QImage(scratch_w, scratch_h, QImage.Format.Format_RGBA8888)
            qimg.fill(Qt.GlobalColor.transparent)
            painter = QPainter(qimg)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, bool(config.antialias))
            painter.setFont(font)
            painter.setPen(color)
            painter.drawText(0, 0, scratch_w, scratch_h, Qt.AlignmentFlag.AlignCenter, text)
            painter.end()
            pil = _qimage_to_pil_rgba(qimg)
            bbox = pil.getbbox()
            if bbox is not None:
                glyph_img = pil.crop(bbox)
                max_w = max(max_w, glyph_img.width)
                max_h = max(max_h, glyph_img.height)
                cropped.append(glyph_img)
            else:
                cropped.append(None)

        if config.auto_size:
            width, height = max_w, max_h
        else:
            width = max(1, int(config.width))
            height = max(1, int(config.height))

        frames: List[Frame] = []
        for glyph_img in cropped:
            canvas = Image.new("RGBA", (width, height), bg_color)
            if glyph_img is not None:
                ox, oy = _align_offset(width, height, glyph_img.width, glyph_img.height, h_align, v_align)
                canvas.paste(glyph_img, (ox, oy), glyph_img)
            frames.append(Frame(canvas))
        return frames

    per_frame_fonts: List[QFont] = []
    per_frame_colors: List[QColor] = []
    max_w = 1
    max_h = 1
    for i, text in enumerate(texts):
        font = _make_font(config.effective_size(i))
        color = _make_color(config.effective_color(i))
        per_frame_fonts.append(font)
        per_frame_colors.append(color)
        if config.auto_size:
            metrics = QFontMetrics(font)
            rect = metrics.boundingRect(text)
            max_w = max(max_w, rect.width(), metrics.horizontalAdvance(text))
            max_h = max(max_h, metrics.height(), rect.height())

    if config.auto_size:
        width, height = max_w, max_h
    else:
        width = max(1, int(config.width))
        height = max(1, int(config.height))

    alignment = _qt_alignment(h_align, v_align)
    frames = []
    for i, text in enumerate(texts):
        qimg = QImage(width, height, QImage.Format.Format_RGBA8888)
        if custom_bg_qcolor is not None:
            qimg.fill(custom_bg_qcolor)
        else:
            qimg.fill(Qt.GlobalColor.black if opaque_black_bg else Qt.GlobalColor.transparent)
        painter = QPainter(qimg)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, bool(config.antialias))
        painter.setFont(per_frame_fonts[i])
        painter.setPen(per_frame_colors[i])
        painter.drawText(0, 0, width, height, alignment, text)
        painter.end()
        frames.append(Frame(_qimage_to_pil_rgba(qimg)))

    return frames
