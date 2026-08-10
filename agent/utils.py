"""
agent/utils.py
--------------
Shared helpers for the agent layer.
"""

from __future__ import annotations


def extract_text(content) -> str:
    """
    Flatten a LangChain chunk's content into plain streamable text.

    With tools bound, Anthropic streams content as a list of blocks
    (text + tool_use). We only want the text pieces.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "".join(parts)
    return ""
