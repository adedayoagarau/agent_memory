"""
Unit tests for LocalFilesystemMemoryTool.
Exercises every command plus path-traversal guard.
"""
import shutil
import sys
import tempfile
from pathlib import Path

# Import from the outputs directory
sys.path.insert(0, str(Path(__file__).resolve().parent))

from memory_backend import LocalFilesystemMemoryTool
from anthropic.types.beta import (
    BetaMemoryTool20250818ViewCommand,
    BetaMemoryTool20250818CreateCommand,
    BetaMemoryTool20250818StrReplaceCommand,
    BetaMemoryTool20250818InsertCommand,
    BetaMemoryTool20250818DeleteCommand,
    BetaMemoryTool20250818RenameCommand,
)


def _view(path, view_range=None):
    return BetaMemoryTool20250818ViewCommand(
        command="view", path=path, view_range=view_range
    )


def _create(path, file_text):
    return BetaMemoryTool20250818CreateCommand(
        command="create", path=path, file_text=file_text
    )


def _replace(path, old_str, new_str):
    return BetaMemoryTool20250818StrReplaceCommand(
        command="str_replace", path=path, old_str=old_str, new_str=new_str
    )


def _insert(path, insert_line, insert_text):
    return BetaMemoryTool20250818InsertCommand(
        command="insert", path=path, insert_line=insert_line, insert_text=insert_text
    )


def _delete(path):
    return BetaMemoryTool20250818DeleteCommand(command="delete", path=path)


def _rename(old_path, new_path):
    return BetaMemoryTool20250818RenameCommand(
        command="rename", old_path=old_path, new_path=new_path
    )


def run():
    tmp = tempfile.mkdtemp(prefix="memtest_")
    print(f"Temp root: {tmp}")
    mem = LocalFilesystemMemoryTool(base_path=tmp)

    passed, failed = 0, 0

    def ok(label, cond, detail=""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print(f"  PASS  {label}")
        else:
            failed += 1
            print(f"  FAIL  {label}  {detail}")

    # 1. Empty directory listing
    out = mem.view(_view("/memories"))
    ok("view empty /memories", "(empty)" in out, out)

    # 2. Create a top-level file
    out = mem.create(_create("/memories/user_profile.md", "Name: Adedayo\nRole: Content designer\n"))
    ok("create user_profile.md", "created successfully" in out, out)

    # 3. Create a nested file (auto-mkdir)
    out = mem.create(_create("/memories/projects/memory_article.md", "Status: drafting\n"))
    ok("create nested projects/memory_article.md", "created successfully" in out, out)

    # 4. Directory listing now shows both
    out = mem.view(_view("/memories"))
    ok("listing shows user_profile.md", "user_profile.md" in out, out)
    ok("listing shows projects/", "projects/" in out, out)

    # 5. View file contents
    out = mem.view(_view("/memories/user_profile.md"))
    ok("view file with line numbers", "1: Name: Adedayo" in out, out)

    # 6. View with a view_range
    out = mem.view(_view("/memories/user_profile.md", view_range=[2, 2]))
    ok("view_range returns single line", "Role: Content designer" in out and "Name" not in out, out)

    # 7. str_replace
    out = mem.str_replace(_replace("/memories/user_profile.md", "Content designer", "AI content designer"))
    ok("str_replace success", "has been edited" in out, out)
    out = mem.view(_view("/memories/user_profile.md"))
    ok("str_replace took effect", "AI content designer" in out, out)

    # 8. str_replace on missing text
    try:
        mem.str_replace(_replace("/memories/user_profile.md", "not present", "x"))
        ok("str_replace missing text raises", False)
    except ValueError:
        ok("str_replace missing text raises", True)

    # 9. insert at line 0
    out = mem.insert(_insert("/memories/user_profile.md", 0, "# Profile"))
    ok("insert at line 0", "inserted at line 0" in out, out)
    out = mem.view(_view("/memories/user_profile.md"))
    ok("insert took effect", "# Profile" in out.splitlines()[0], out)

    # 10. rename
    out = mem.rename(_rename("/memories/projects/memory_article.md", "/memories/projects/memory_layer.md"))
    ok("rename success", "Renamed" in out, out)
    out = mem.view(_view("/memories/projects"))
    ok("renamed file appears", "memory_layer.md" in out, out)
    ok("old name gone", "memory_article.md" not in out, out)

    # 11. delete file
    out = mem.delete(_delete("/memories/projects/memory_layer.md"))
    ok("delete file success", "File deleted" in out, out)

    # 12. delete directory
    mem.create(_create("/memories/projects/throwaway.md", "x"))
    out = mem.delete(_delete("/memories/projects"))
    ok("delete directory success", "Directory deleted" in out, out)

    # 13. Cannot delete /memories root
    try:
        mem.delete(_delete("/memories"))
        ok("cannot delete /memories root", False)
    except ValueError:
        ok("cannot delete /memories root", True)

    # 14. Path traversal rejected
    try:
        mem.create(_create("/memories/../escape.md", "bad"))
        ok("reject traversal with ..", False)
    except ValueError:
        ok("reject traversal with ..", True)

    # 15. Path not starting with /memories rejected
    try:
        mem.view(_view("/etc/passwd"))
        ok("reject path outside /memories", False)
    except ValueError:
        ok("reject path outside /memories", True)

    # 16. clear_all_memory
    out = mem.clear_all_memory()
    ok("clear_all_memory", "cleared" in out, out)
    out = mem.view(_view("/memories"))
    ok("memory empty after clear", "(empty)" in out, out)

    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{passed} passed, {failed} failed")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    run()
