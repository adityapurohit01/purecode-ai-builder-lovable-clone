"""
context/history.py — Conversation history with token tracking.

Maintains the full message list, provides an approximate token count,
and exposes a ``build_context_window`` method that injects a
compressed summary when one exists.
"""

from dataclasses import dataclass, field


@dataclass
class ConversationHistory:
    """
    Sliding-window conversation history with automatic token estimation.

    Token estimation uses a rough ``len(content) // 4`` heuristic which
    is close enough for context-budget decisions without requiring a
    real tokeniser.
    """

    messages: list[dict] = field(default_factory=list)
    summary: str = ""
    token_estimate: int = 0

    SUMMARY_THRESHOLD: int = 80_000   # trigger summarisation above this
    KEEP_RECENT: int = 8              # always keep last N messages verbatim

    def add(self, role: str, content: str) -> None:
        """Append a message and update the token estimate."""
        self.messages.append({"role": role, "content": content})
        self.token_estimate += len(content) // 4

    def needs_summarization(self) -> bool:
        """Return ``True`` when estimated tokens exceed the threshold."""
        return self.token_estimate > self.SUMMARY_THRESHOLD

    def build_context_window(self) -> list[dict]:
        """
        Build the list of messages to inject into an LLM call.

        If a summary exists it is prepended as a system message,
        followed by the most recent ``KEEP_RECENT`` messages.
        """
        msgs: list[dict] = []

        if self.summary:
            msgs.append({
                "role": "system",
                "content": (
                    f"<conversation_summary>\n{self.summary}\n"
                    f"</conversation_summary>"
                ),
            })

        recent = self.messages[-self.KEEP_RECENT:]
        msgs.extend(recent)

        return msgs

    def set_summary(self, summary_text: str) -> None:
        """
        Replace the stored summary and trim old messages.

        Keeps only the most recent ``KEEP_RECENT`` messages and resets
        the token estimate based on the retained content.
        """
        self.summary = summary_text
        self.messages = self.messages[-self.KEEP_RECENT:]
        # Recalculate token estimate for remaining messages + summary
        self.token_estimate = len(summary_text) // 4
        for msg in self.messages:
            content = msg.get("content", "")
            if content:
                self.token_estimate += len(content) // 4
