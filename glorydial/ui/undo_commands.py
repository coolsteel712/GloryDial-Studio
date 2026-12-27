"""QUndoCommand implementations for GloryDial Studio."""

from __future__ import annotations

from typing import Any, Callable, List, Optional, Tuple

from PyQt6.QtGui import QUndoCommand

from ..model.block import Block, Frame, Project, TextLayerConfig


class _BaseCommand(QUndoCommand):
    def __init__(self, text: str, refresh_cb: Callable[[], None]):
        super().__init__(text)
        self._refresh_cb = refresh_cb


class MoveBlockCommand(_BaseCommand):
    _MERGE_ID = 1001

    def __init__(
        self,
        project: Project,
        type_id: int,
        old_xy: Tuple[int, int],
        new_xy: Tuple[int, int],
        refresh_cb: Callable[[], None],
    ):
        super().__init__(f"Move block {type_id}", refresh_cb)
        self._project = project
        self._type_id = type_id
        self._old_xy = old_xy
        self._new_xy = new_xy

    def id(self) -> int:
        return self._MERGE_ID

    def mergeWith(self, other: QUndoCommand) -> bool:
        if not isinstance(other, MoveBlockCommand):
            return False
        if other._type_id != self._type_id or other._project is not self._project:
            return False
        self._new_xy = other._new_xy
        return True

    def redo(self) -> None:
        block = self._project.blocks.get(self._type_id)
        if block is not None:
            block.x, block.y = self._new_xy
        self._refresh_cb()

    def undo(self) -> None:
        block = self._project.blocks.get(self._type_id)
        if block is not None:
            block.x, block.y = self._old_xy
        self._refresh_cb()


class SetPropertyCommand(_BaseCommand):
    def __init__(
        self,
        project: Project,
        type_id: int,
        field: str,
        old_val,
        new_val,
        refresh_cb: Callable[[], None],
    ):
        super().__init__(f"Change {field}", refresh_cb)
        self._project = project
        self._type_id = type_id
        self._field = field
        self._old_val = old_val
        self._new_val = new_val

    def redo(self) -> None:
        block = self._project.blocks.get(self._type_id)
        if block is not None:
            setattr(block, self._field, self._new_val)
        self._refresh_cb()

    def undo(self) -> None:
        block = self._project.blocks.get(self._type_id)
        if block is not None:
            setattr(block, self._field, self._old_val)
        self._refresh_cb()


class ToggleVisibilityCommand(_BaseCommand):
    def __init__(
        self,
        project: Project,
        type_id: int,
        old_visible: bool,
        new_visible: bool,
        refresh_cb: Callable[[], None],
    ):
        super().__init__("Toggle visibility", refresh_cb)
        self._project = project
        self._type_id = type_id
        self._old_visible = old_visible
        self._new_visible = new_visible

    def redo(self) -> None:
        block = self._project.blocks.get(self._type_id)
        if block is not None:
            block.visible = self._new_visible
        self._refresh_cb()

    def undo(self) -> None:
        block = self._project.blocks.get(self._type_id)
        if block is not None:
            block.visible = self._old_visible
        self._refresh_cb()


class ToggleLockCommand(_BaseCommand):
    def __init__(
        self,
        project: Project,
        type_id: int,
        old_locked: bool,
        new_locked: bool,
        refresh_cb: Callable[[], None],
    ):
        super().__init__("Lock block" if new_locked else "Unlock block", refresh_cb)
        self._project = project
        self._type_id = type_id
        self._old_locked = old_locked
        self._new_locked = new_locked

    def redo(self) -> None:
        block = self._project.blocks.get(self._type_id)
        if block is not None:
            block.locked = self._new_locked
        self._refresh_cb()

    def undo(self) -> None:
        block = self._project.blocks.get(self._type_id)
        if block is not None:
            block.locked = self._old_locked
        self._refresh_cb()


class DuplicateBlockCommand(_BaseCommand):
    def __init__(
        self,
        project: Project,
        source_block: Block,
        target_type_id: int,
        refresh_cb: Callable[[Optional[int]], None],
    ):
        super().__init__(
            f"Duplicate block {source_block.type_id} -> {target_type_id}",
            lambda: refresh_cb(target_type_id),
        )
        self._project = project
        self._source_type_id = source_block.type_id
        self._target_type_id = target_type_id
        self._select_cb = refresh_cb
        self._cloned: Block = Block(
            type_id=target_type_id,
            x=source_block.x,
            y=source_block.y,
            animation_speed=source_block.animation_speed,
            image_index=source_block.image_index,
            black_is_transparent=source_block.black_is_transparent,
            arrow_full_length=source_block.arrow_full_length,
            arrow_length_to_center=source_block.arrow_length_to_center,
            arrow_width=source_block.arrow_width,
            frames=[Frame(f.image.copy()) for f in source_block.frames],
            visible=source_block.visible,
            locked=False,
            digit_glyph_offset=source_block.digit_glyph_offset,
            weekday_monday_frame=source_block.weekday_monday_frame,
            text_config=source_block.text_config.copy() if source_block.text_config is not None else None,
            background_color=source_block.background_color,
        )

    def redo(self) -> None:
        self._project.blocks[self._target_type_id] = self._cloned
        self._select_cb(self._target_type_id)

    def undo(self) -> None:
        self._project.remove_block(self._target_type_id)
        self._select_cb(self._source_type_id)


class AddBlockCommand(_BaseCommand):
    def __init__(
        self,
        project: Project,
        type_id: int,
        refresh_cb: Callable[[Optional[int]], None],
    ):
        super().__init__(f"Add block {type_id}", lambda: refresh_cb(self._type_id))
        self._project = project
        self._type_id = type_id
        self._select_cb = refresh_cb
        self._block: Optional[Block] = None

    def redo(self) -> None:
        if self._block is None:
            self._block = self._project.add_block(self._type_id)
        else:
            self._project.blocks[self._type_id] = self._block
        self._select_cb(self._type_id)

    def undo(self) -> None:
        self._project.remove_block(self._type_id)
        self._select_cb(None)


class DeleteBlockCommand(_BaseCommand):
    def __init__(
        self,
        project: Project,
        block: Block,
        refresh_cb: Callable[[Optional[int]], None],
    ):
        super().__init__(f"Delete block {block.type_id}", lambda: refresh_cb(None))
        self._project = project
        self._block = block
        self._type_id = block.type_id
        self._select_cb = refresh_cb

    def redo(self) -> None:
        self._project.remove_block(self._type_id)
        self._select_cb(None)

    def undo(self) -> None:
        self._project.blocks[self._type_id] = self._block
        self._select_cb(self._type_id)


class ReplaceFramesCommand(_BaseCommand):
    def __init__(
        self,
        project: Project,
        type_id: int,
        old_frames: List[Frame],
        new_frames: List[Frame],
        text: str,
        refresh_cb: Callable[[], None],
        old_frame_texts: Optional[List[str]] = None,
        new_frame_texts: Optional[List[str]] = None,
    ):
        super().__init__(text, refresh_cb)
        self._project = project
        self._type_id = type_id
        self._old_frames = list(old_frames)
        self._new_frames = list(new_frames)
        self._old_frame_texts = list(old_frame_texts) if old_frame_texts is not None else None
        self._new_frame_texts = list(new_frame_texts) if new_frame_texts is not None else None

    def redo(self) -> None:
        block = self._project.blocks.get(self._type_id)
        if block is not None:
            block.frames = list(self._new_frames)
            if self._new_frame_texts is not None and block.text_config is not None:
                block.text_config.frame_texts = list(self._new_frame_texts)
        self._refresh_cb()

    def undo(self) -> None:
        block = self._project.blocks.get(self._type_id)
        if block is not None:
            block.frames = list(self._old_frames)
            if self._old_frame_texts is not None and block.text_config is not None:
                block.text_config.frame_texts = list(self._old_frame_texts)
        self._refresh_cb()


class MoveBlocksCommand(_BaseCommand):
    _MERGE_ID = 1002

    def __init__(
        self,
        project: Project,
        moves: List[Tuple[int, Tuple[int, int], Tuple[int, int]]],
        refresh_cb: Callable[[], None],
        text: Optional[str] = None,
    ):
        label = text or (f"Move block {moves[0][0]}" if len(moves) == 1 else f"Move {len(moves)} blocks")
        super().__init__(label, refresh_cb)
        self._project = project
        self._moves = list(moves)

    def id(self) -> int:
        return self._MERGE_ID

    def mergeWith(self, other: QUndoCommand) -> bool:
        if not isinstance(other, MoveBlocksCommand):
            return False
        if other._project is not self._project:
            return False
        if [m[0] for m in self._moves] != [m[0] for m in other._moves]:
            return False
        self._moves = [
            (tid, old_xy, other_new_xy)
            for (tid, old_xy, _), (_, _, other_new_xy) in zip(self._moves, other._moves)
        ]
        return True

    def redo(self) -> None:
        for type_id, _old_xy, new_xy in self._moves:
            block = self._project.blocks.get(type_id)
            if block is not None:
                block.x, block.y = new_xy
        self._refresh_cb()

    def undo(self) -> None:
        for type_id, old_xy, _new_xy in self._moves:
            block = self._project.blocks.get(type_id)
            if block is not None:
                block.x, block.y = old_xy
        self._refresh_cb()


class SetBlocksPropertyCommand(_BaseCommand):
    def __init__(
        self,
        project: Project,
        field: str,
        changes: List[Tuple[int, Any, Any]],
        refresh_cb: Callable[[], None],
    ):
        label = f"Change {field}" if len(changes) == 1 else f"Change {field} ({len(changes)} blocks)"
        super().__init__(label, refresh_cb)
        self._project = project
        self._field = field
        self._changes = list(changes)

    def redo(self) -> None:
        for type_id, _old_val, new_val in self._changes:
            block = self._project.blocks.get(type_id)
            if block is not None:
                setattr(block, self._field, new_val)
        self._refresh_cb()

    def undo(self) -> None:
        for type_id, old_val, _new_val in self._changes:
            block = self._project.blocks.get(type_id)
            if block is not None:
                setattr(block, self._field, old_val)
        self._refresh_cb()


class DeleteBlocksCommand(_BaseCommand):
    def __init__(
        self,
        project: Project,
        blocks: List[Block],
        select_cb: Callable[[List[int]], None],
    ):
        label = (
            f"Delete block {blocks[0].type_id}"
            if len(blocks) == 1
            else f"Delete {len(blocks)} blocks"
        )
        super().__init__(label, lambda: select_cb([]))
        self._project = project
        self._blocks = list(blocks)
        self._select_cb = select_cb

    def redo(self) -> None:
        for block in self._blocks:
            self._project.remove_block(block.type_id)
        self._select_cb([])

    def undo(self) -> None:
        ids = []
        for block in self._blocks:
            self._project.blocks[block.type_id] = block
            ids.append(block.type_id)
        self._select_cb(ids)


class SetTextConfigCommand(_BaseCommand):
    """Undoable text-layer update for one or more blocks."""

    def __init__(
        self,
        project: Project,
        changes: List[
            Tuple[
                int,
                Optional[TextLayerConfig],
                List[Frame],
                bool,
                int,
                Optional[TextLayerConfig],
                List[Frame],
                bool,
                int,
            ]
        ],
        text: str,
        refresh_cb: Callable[[], None],
    ):
        super().__init__(text, refresh_cb)
        self._project = project
        self._changes = list(changes)

    def redo(self) -> None:
        for (
            type_id,
            _old_cfg,
            _old_frames,
            _old_bit,
            _old_offset,
            new_cfg,
            new_frames,
            new_bit,
            new_offset,
        ) in self._changes:
            block = self._project.blocks.get(type_id)
            if block is not None:
                block.text_config = new_cfg.copy() if new_cfg is not None else None
                block.frames = list(new_frames)
                block.black_is_transparent = new_bit
                block.digit_glyph_offset = new_offset
        self._refresh_cb()

    def undo(self) -> None:
        for (
            type_id,
            old_cfg,
            old_frames,
            old_bit,
            old_offset,
            _new_cfg,
            _new_frames,
            _new_bit,
            _new_offset,
        ) in self._changes:
            block = self._project.blocks.get(type_id)
            if block is not None:
                block.text_config = old_cfg.copy() if old_cfg is not None else None
                block.frames = list(old_frames)
                block.black_is_transparent = old_bit
                block.digit_glyph_offset = old_offset
        self._refresh_cb()
