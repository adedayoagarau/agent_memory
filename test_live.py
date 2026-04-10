"""
End-to-end test across two 'sessions'.
Session 1: feed the agent durable user facts.
Session 2: fresh message list, ask a question that should only be
answerable if memory persisted.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from anthropic import Anthropic

# In this sandbox we don't have an ANTHROPIC_API_KEY, but we do have an
# OAuth token. The SDK supports it via auth_token=.
_OAUTH = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
_API_KEY = os.environ.get("ANTHROPIC_API_KEY") or None


def _make_client():
    if _API_KEY:
        return Anthropic(api_key=_API_KEY)
    if _OAUTH:
        return Anthropic(
            auth_token=_OAUTH,
            default_headers={"anthropic-beta": "oauth-2025-04-20"},
        )
    raise RuntimeError("No credentials available")
from anthropic.types.beta import BetaMessageParam

from memory_backend import LocalFilesystemMemoryTool
from system_prompt import SYSTEM_PROMPT

MODEL = "claude-sonnet-4-5"
MAX_TOKENS = 2048


def run_turn(client, memory, messages, user_text, label):
    print(f"\n--- {label} ---")
    print(f"USER: {user_text}")
    messages.append({"role": "user", "content": user_text})

    runner = client.beta.messages.tool_runner(
        betas=["context-management-2025-06-27"],
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=messages,
        tools=[memory],
    )

    tool_calls_seen = []
    final_text = ""

    for message in runner:
        assistant_content = []
        for block in message.content:
            if block.type == "text":
                final_text = block.text
                assistant_content.append({"type": "text", "text": block.text})
            elif block.type == "tool_use" and block.name == "memory":
                cmd = (block.input or {}).get("command", "?")
                path = (block.input or {}).get("path", "")
                tool_calls_seen.append(f"{cmd} {path}".strip())
                assistant_content.append({
                    "type": "tool_use",
                    "id": block.id,
                    "name": block.name,
                    "input": block.input,
                })

        if assistant_content:
            messages.append({"role": "assistant", "content": assistant_content})

        tool_response = runner.generate_tool_call_response()
        if tool_response and tool_response["content"]:
            messages.append({"role": "user", "content": tool_response["content"]})

    if tool_calls_seen:
        print(f"TOOL CALLS: {tool_calls_seen}")
    print(f"AGENT: {final_text}")
    return final_text, tool_calls_seen


def main():
    tmp = tempfile.mkdtemp(prefix="memlive_")
    print(f"Memory root: {tmp}/memories")
    client = _make_client()

    # ---------- SESSION 1 ----------
    memory = LocalFilesystemMemoryTool(base_path=tmp)
    messages: list[BetaMessageParam] = []

    run_turn(client, memory, messages,
             "Hi. Quick intro: my name is Adedayo, I'm a content designer "
             "working on an AI memory article series. I prefer short, "
             "direct responses without headers or bullet points unless I "
             "ask. My current active project is 'memory-layer-guide'.",
             "Session 1 turn 1")

    run_turn(client, memory, messages,
             "One more thing: I'm based in Lagos and I work primarily in "
             "Python and TypeScript.",
             "Session 1 turn 2")

    # Inspect files on disk after session 1
    print("\n--- FILES ON DISK AFTER SESSION 1 ---")
    root = Path(tmp) / "memories"
    found_files = []
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = p.relative_to(root)
            found_files.append(str(rel))
            content = p.read_text()
            print(f"\n/memories/{rel}:")
            print(content)

    if not found_files:
        print("NO MEMORY FILES WERE WRITTEN — test failed.")
        sys.exit(1)

    # ---------- SESSION 2 (fresh messages, same memory root) ----------
    memory2 = LocalFilesystemMemoryTool(base_path=tmp)
    messages2: list[BetaMessageParam] = []

    final_text, tool_calls = run_turn(
        client, memory2, messages2,
        "Without me telling you again: what's my name, what project am I "
        "working on, and what's my preferred response style?",
        "Session 2 turn 1 (fresh context)",
    )

    # ---------- VERIFY ----------
    checks = {
        "mentions 'Adedayo'": "adedayo" in final_text.lower(),
        "mentions 'memory-layer-guide' or similar": any(
            k in final_text.lower() for k in ["memory-layer", "memory layer guide", "memory layer-guide", "memory-layer-guide"]
        ),
        "mentions short/direct style": any(
            k in final_text.lower() for k in ["short", "direct", "no headers", "no bullet", "without headers", "without bullet", "concise"]
        ),
        "made at least one view call in session 2": any(c.startswith("view") for c in tool_calls),
    }

    print("\n--- VERIFICATION ---")
    all_pass = True
    for label, result in checks.items():
        marker = "PASS" if result else "FAIL"
        if not result:
            all_pass = False
        print(f"  {marker}  {label}")

    print("\nResult:", "ALL CHECKS PASSED" if all_pass else "SOME CHECKS FAILED")
    shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(0 if all_pass else 2)


if __name__ == "__main__":
    main()
