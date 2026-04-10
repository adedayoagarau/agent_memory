"""
Local filesystem backend for the Anthropic memory tool.
Adapted from anthropic-sdk-python/examples/memory/basic.py.
"""
import shutil
from pathlib import Path
from typing import List
from typing_extensions import override

from anthropic.lib.tools import BetaAbstractMemoryTool
from anthropic.types.beta import (
    BetaMemoryTool20250818ViewCommand,
    BetaMemoryTool20250818CreateCommand,
    BetaMemoryTool20250818StrReplaceCommand,
    BetaMemoryTool20250818InsertCommand,
    BetaMemoryTool20250818DeleteCommand,
    BetaMemoryTool20250818RenameCommand,
)


class LocalFilesystemMemoryTool(BetaAbstractMemoryTool):
    """File-based memory storage. All paths are rooted at ./memory/memories."""

    def __init__(self, base_path: str = "./memory"):
        super().__init__()
        self.base_path = Path(base_path)
        self.memory_root = self.base_path / "memories"
        self.memory_root.mkdir(parents=True, exist_ok=True)

    def _validate_path(self, path: str) -> Path:
        """Ensure every path lives inside /memories. Block directory traversal."""
        if not path.startswith("/memories"):
            raise ValueError(f"Path must start with /memories, got: {path}")

        relative = path[len("/memories"):].lstrip("/")
        full = self.memory_root / relative if relative else self.memory_root

        try:
            full.resolve().relative_to(self.memory_root.resolve())
        except ValueError as e:
            raise ValueError(f"Path {path} would escape /memories") from e

        return full

    @override
    def view(self, command: BetaMemoryTool20250818ViewCommand) -> str:
        full = self._validate_path(command.path)

        if full.is_dir():
            items: List[str] = []
            for item in sorted(full.iterdir()):
                if item.name.startswith("."):
                    continue
                items.append(f"{item.name}/" if item.is_dir() else item.name)
            listing = "\n".join(f"- {i}" for i in items) if items else "(empty)"
            return f"Directory: {command.path}\n{listing}"

        if full.is_file():
            content = full.read_text(encoding="utf-8")
            lines = content.splitlines()
            view_range = command.view_range
            if view_range:
                start = max(1, view_range[0]) - 1
                end = len(lines) if view_range[1] == -1 else view_range[1]
                lines = lines[start:end]
                start_num = start + 1
            else:
                start_num = 1
            return "\n".join(f"{i + start_num:4d}: {line}" for i, line in enumerate(lines))

        raise RuntimeError(f"Path not found: {command.path}")

    @override
    def create(self, command: BetaMemoryTool20250818CreateCommand) -> str:
        full = self._validate_path(command.path)
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(command.file_text, encoding="utf-8")
        return f"File created successfully at {command.path}"

    @override
    def str_replace(self, command: BetaMemoryTool20250818StrReplaceCommand) -> str:
        full = self._validate_path(command.path)
        if not full.is_file():
            raise FileNotFoundError(f"File not found: {command.path}")

        content = full.read_text(encoding="utf-8")
        count = content.count(command.old_str)
        if count == 0:
            raise ValueError(f"Text not found in {command.path}")
        if count > 1:
            raise ValueError(f"old_str appears {count} times in {command.path}. Must be unique.")

        full.write_text(content.replace(command.old_str, command.new_str), encoding="utf-8")
        return f"File {command.path} has been edited"

    @override
    def insert(self, command: BetaMemoryTool20250818InsertCommand) -> str:
        full = self._validate_path(command.path)
        if not full.is_file():
            raise FileNotFoundError(f"File not found: {command.path}")

        lines = full.read_text(encoding="utf-8").splitlines()
        if command.insert_line < 0 or command.insert_line > len(lines):
            raise ValueError(f"Invalid insert_line {command.insert_line}. Range: 0-{len(lines)}")

        lines.insert(command.insert_line, command.insert_text.rstrip("\n"))
        full.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return f"Text inserted at line {command.insert_line} in {command.path}"

    @override
    def delete(self, command: BetaMemoryTool20250818DeleteCommand) -> str:
        if command.path == "/memories":
            raise ValueError("Cannot delete the /memories directory itself")

        full = self._validate_path(command.path)
        if full.is_file():
            full.unlink()
            return f"File deleted: {command.path}"
        if full.is_dir():
            shutil.rmtree(full)
            return f"Directory deleted: {command.path}"
        raise FileNotFoundError(f"Path not found: {command.path}")

    @override
    def rename(self, command: BetaMemoryTool20250818RenameCommand) -> str:
        old_full = self._validate_path(command.old_path)
        new_full = self._validate_path(command.new_path)
        if not old_full.exists():
            raise FileNotFoundError(f"Source not found: {command.old_path}")
        if new_full.exists():
            raise ValueError(f"Destination exists: {command.new_path}")

        new_full.parent.mkdir(parents=True, exist_ok=True)
        old_full.rename(new_full)
        return f"Renamed {command.old_path} to {command.new_path}"

    @override
    def clear_all_memory(self) -> str:
        if self.memory_root.exists():
            shutil.rmtree(self.memory_root)
        self.memory_root.mkdir(parents=True, exist_ok=True)
        return "All memory cleared"
