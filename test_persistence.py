"""
Simulated two-session persistence test.

This does NOT call the Anthropic API. It simulates the exact tool-call
sequence a well-behaved model would produce under the memory policy,
then creates a fresh backend pointed at the same root and verifies the
'next session' can read what the 'previous session' wrote.

This is enough to prove the backend + the two-process model work.
The fully live test lives in test_live.py and needs ANTHROPIC_API_KEY.
"""
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from memory_backend import LocalFilesystemMemoryTool
from anthropic.types.beta import (
    BetaMemoryTool20250818ViewCommand,
    BetaMemoryTool20250818CreateCommand,
    BetaMemoryTool20250818StrReplaceCommand,
)


def _view(path):
    return BetaMemoryTool20250818ViewCommand(command="view", path=path)


def _create(path, text):
    return BetaMemoryTool20250818CreateCommand(command="create", path=path, file_text=text)


def _replace(path, old, new):
    return BetaMemoryTool20250818StrReplaceCommand(
        command="str_replace", path=path, old_str=old, new_str=new
    )


def run():
    tmp = tempfile.mkdtemp(prefix="memsim_")
    print(f"Shared memory root: {tmp}/memories\n")

    # ============ SESSION 1 ============
    print("=== SESSION 1: user introduces themselves ===")
    mem = LocalFilesystemMemoryTool(base_path=tmp)

    # Policy says: view /memories first. It's empty on first run.
    print(mem.view(_view("/memories")))

    # User turn 1: core identity + preferences + active project
    print(mem.create(_create(
        "/memories/user_profile.md",
        "Name: Adedayo\n"
        "Role: Content designer\n"
        "Location: Lagos\n"
        "Primary languages: Python, TypeScript\n",
    )))
    print(mem.create(_create(
        "/memories/preferences.md",
        "Response style: short and direct.\n"
        "No headers or bullet points unless explicitly requested.\n",
    )))
    print(mem.create(_create(
        "/memories/projects/memory_layer_guide.md",
        "Status: drafting\n"
        "Topic: Building a file-backed memory layer for an AI agent.\n",
    )))

    # User turn 2: correction — supersede an older fact
    print(mem.str_replace(_replace(
        "/memories/user_profile.md",
        "Role: Content designer",
        "Role: AI content designer",
    )))

    # Show what's on disk at end of session 1
    print("\n--- Files on disk after session 1 ---")
    root = Path(tmp) / "memories"
    for p in sorted(root.rglob("*")):
        if p.is_file():
            print(f"\n/memories/{p.relative_to(root)}:")
            print(p.read_text())

    # ============ SESSION 2 (brand new backend instance, same root) ============
    print("\n=== SESSION 2: fresh agent boot, same memory root ===")
    mem2 = LocalFilesystemMemoryTool(base_path=tmp)  # fresh instance

    # Policy: view /memories before replying. Must show the files we wrote.
    listing = mem2.view(_view("/memories"))
    print(listing)

    profile = mem2.view(_view("/memories/user_profile.md"))
    print("\nuser_profile.md ->")
    print(profile)

    prefs = mem2.view(_view("/memories/preferences.md"))
    print("\npreferences.md ->")
    print(prefs)

    project = mem2.view(_view("/memories/projects/memory_layer_guide.md"))
    print("\nprojects/memory_layer_guide.md ->")
    print(project)

    # ============ VERIFY ============
    checks = {
        "listing shows user_profile.md": "user_profile.md" in listing,
        "listing shows preferences.md": "preferences.md" in listing,
        "listing shows projects/": "projects/" in listing,
        "superseded role survived": "AI content designer" in profile,
        "old role gone": "Role: Content designer\n" not in profile,
        "preferences carry 'short and direct'": "short and direct" in prefs,
        "project status carried over": "Status: drafting" in project,
    }

    print("\n--- VERIFICATION ---")
    all_pass = True
    for label, ok in checks.items():
        marker = "PASS" if ok else "FAIL"
        if not ok:
            all_pass = False
        print(f"  {marker}  {label}")

    print("\nResult:", "ALL PERSISTENCE CHECKS PASSED" if all_pass else "FAILED")
    shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    run()
