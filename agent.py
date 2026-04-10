"""
Terminal-based conversational agent with durable file-backed memory.
Run: python agent.py
Commands: /quit, /memory_view, /memory_clear
"""
from anthropic import Anthropic
from anthropic.types.beta import BetaMessageParam, BetaContentBlockParam

from memory_backend import LocalFilesystemMemoryTool
from system_prompt import SYSTEM_PROMPT

MODEL = "claude-sonnet-4-5"
MAX_TOKENS = 2048


def run_agent():
    client = Anthropic()
    memory = LocalFilesystemMemoryTool(base_path="./memory")
    messages: list[BetaMessageParam] = []

    print("Agent ready. Commands: /quit, /memory_view, /memory_clear\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        if not user_input:
            continue

        if user_input == "/quit":
            print("Goodbye.")
            break

        if user_input == "/memory_view":
            _print_memory_tree(memory)
            continue

        if user_input == "/memory_clear":
            confirm = input("Delete everything Claude remembers about you? [y/N] ").strip().lower()
            if confirm == "y":
                print(memory.clear_all_memory())
            continue

        messages.append({"role": "user", "content": user_input})

        runner = client.beta.messages.tool_runner(
            betas=["context-management-2025-06-27"],
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=messages,
            tools=[memory],
        )

        for message in runner:
            assistant_content: list[BetaContentBlockParam] = []

            for block in message.content:
                if block.type == "text":
                    print(f"\nAgent: {block.text}\n")
                    assistant_content.append({"type": "text", "text": block.text})
                elif block.type == "tool_use" and block.name == "memory":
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


def _print_memory_tree(memory: LocalFilesystemMemoryTool):
    root = memory.memory_root
    if not any(root.iterdir()):
        print("(Claude has no memory of you yet.)")
        return
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rel = path.relative_to(root)
            print(f"  /memories/{rel}")


if __name__ == "__main__":
    run_agent()
