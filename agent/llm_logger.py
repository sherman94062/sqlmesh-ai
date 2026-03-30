"""Transparent logging for all LLM calls.

Wraps anthropic.Anthropic to log system prompts, user messages,
model parameters, token usage, and responses. Enable/disable via
LLM_DEBUG environment variable or toggle at runtime.
"""

import functools
import os
import time
import textwrap

import anthropic

# Module-level toggle: set LLM_DEBUG=1 in .env or environment
_debug_enabled = os.environ.get("LLM_DEBUG", "0") == "1"

# ANSI colors for terminal output
_DIM = "\033[2m"
_CYAN = "\033[36m"
_YELLOW = "\033[33m"
_GREEN = "\033[32m"
_MAGENTA = "\033[35m"
_RESET = "\033[0m"
_BOLD = "\033[1m"


def set_debug(enabled: bool):
    """Toggle LLM debug logging at runtime."""
    global _debug_enabled
    _debug_enabled = enabled


def is_debug() -> bool:
    return _debug_enabled


def _truncate(text: str, max_len: int = 500) -> str:
    if len(text) <= max_len:
        return text
    return text[:max_len] + f"... ({len(text) - max_len} more chars)"


def _indent(text: str, prefix: str = "    ") -> str:
    return textwrap.indent(text, prefix)


def _log_section(label: str, content: str, color: str = _DIM):
    print(f"{color}{_BOLD}  [{label}]{_RESET}")
    print(f"{color}{_indent(content)}{_RESET}")


def logged_create(client: anthropic.Anthropic, **kwargs) -> anthropic.types.Message:
    """Call client.messages.create() with full logging of inputs and outputs."""
    if not _debug_enabled:
        return client.messages.create(**kwargs)

    model = kwargs.get("model", "unknown")
    max_tokens = kwargs.get("max_tokens", "default")
    system = kwargs.get("system", "")
    messages = kwargs.get("messages", [])
    temperature = kwargs.get("temperature", "default")

    # --- Log request ---
    print(f"\n{_CYAN}{'=' * 70}{_RESET}")
    print(f"{_CYAN}{_BOLD}  LLM CALL{_RESET}")
    print(f"{_CYAN}{'=' * 70}{_RESET}")
    print(f"{_CYAN}  model:      {model}{_RESET}")
    print(f"{_CYAN}  max_tokens: {max_tokens}{_RESET}")
    if temperature != "default":
        print(f"{_CYAN}  temperature: {temperature}{_RESET}")

    if system:
        _log_section("SYSTEM PROMPT", _truncate(system, 1500), _YELLOW)

    for msg in messages:
        role = msg.get("role", "unknown")
        content = msg.get("content", "")
        if isinstance(content, list):
            content = "\n".join(
                block.get("text", str(block)) for block in content
            )
        color = _GREEN if role == "user" else _MAGENTA
        _log_section(f"{role.upper()} MESSAGE", _truncate(str(content), 1000), color)

    # --- Execute ---
    start = time.time()
    response = client.messages.create(**kwargs)
    elapsed_ms = int((time.time() - start) * 1000)

    # --- Log response ---
    response_text = ""
    if response.content:
        response_text = response.content[0].text

    usage = response.usage
    input_tokens = usage.input_tokens if usage else "?"
    output_tokens = usage.output_tokens if usage else "?"

    _log_section("RESPONSE", _truncate(response_text, 1000), _MAGENTA)

    print(f"{_DIM}  tokens: {input_tokens} in / {output_tokens} out  |  {elapsed_ms}ms{_RESET}")
    print(f"{_CYAN}{'=' * 70}{_RESET}\n")

    return response
