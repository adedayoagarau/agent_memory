"""
Run a librarian pass over /memories to remove stale and redundant entries.
Run: python memory_defrag.py
"""
from anthropic import Anthropic
from memory_backend import LocalFilesystemMemoryTool

DEFRAG_PROMPT = """You are auditing a /memories directory for staleness, \
redundancy, and contradiction. You are NOT helping a user with a task. \
You are a librarian cleaning shelves.

Your job:
1. View every file in /memories.
2. For each file, decide whether the content is still likely to be true \
   and useful. If a project file describes work that appears complete or \
   abandoned, delete it. If two files contain overlapping facts, \
   consolidate them. If a preference contradicts a newer one elsewhere in \
   the directory, keep the newer one and delete the older.
3. After each change, briefly note what you did and why.
4. If a file is fine, leave it alone.

Err on the side of deleting. A slightly sparser memory is better than \
one cluttered with stale facts. When you are done, summarize the \
changes you made.
"""


def defrag():
    client = Anthropic()
    memory = LocalFilesystemMemoryTool(base_path="./memory")

    runner = client.beta.messages.tool_runner(
        betas=["context-management-2025-06-27"],
        model="claude-sonnet-4-5",
        max_tokens=4096,
        system=DEFRAG_PROMPT,
        messages=[{"role": "user", "content": "Run the audit now."}],
        tools=[memory],
    )

    for message in runner:
        for block in message.content:
            if block.type == "text":
                print(block.text)
        runner.generate_tool_call_response()


if __name__ == "__main__":
    defrag()
