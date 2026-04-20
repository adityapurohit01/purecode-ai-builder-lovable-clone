"""
context/summarizer.py — LLM-powered conversation compression.

When the conversation token budget is exhausted, this module calls
the NVIDIA NIM endpoint to produce a compact summary of older
messages, keeping only the most recent ones verbatim.
"""

import asyncio
from openai import AsyncOpenAI, RateLimitError
from config import settings

SUMMARIZE_PROMPT = """You are a context compressor for an AI coding agent session.

Summarize the conversation below into a compact summary that preserves:
1. What project is being built and its tech stack
2. What files have been created/modified
3. Key decisions made
4. Current state of the project
5. Any unresolved issues

Be concise. Target 300-500 words. Focus on technical facts, not conversation.

Conversation to summarize:
{conversation}

Output the summary directly, no preamble."""


class ContextSummarizer:
    """Compress older conversation messages into a short summary via LLM."""

    def __init__(self):
        self.client = AsyncOpenAI(
            base_url=settings.nvidia_base_url,
            api_key=settings.nvidia_api_key,
        )

    async def summarize(self, messages: list[dict]) -> list[dict]:
        """
        Compress *messages* into a shorter list.

        Keeps the last 6 messages verbatim and summarises everything
        older into a single system message.

        Returns the new (shorter) message list.
        """
        KEEP_RECENT = 6

        if len(messages) <= KEEP_RECENT:
            return messages

        # ── Partition ───────────────────────────────────────────
        to_summarize = messages[:-KEEP_RECENT]
        recent = messages[-KEEP_RECENT:]

        # ── Format conversation for the summariser ──────────────
        conv_text = "\n\n".join(
            f"[{m.get('role', 'unknown').upper()}]: "
            f"{str(m.get('content', ''))[:500]}"
            for m in to_summarize
        )

        # ── Call LLM with retry on rate limit ───────────────────
        summary_text = await self._call_with_retry(conv_text)

        # ── Build compressed message list ───────────────────────
        new_messages = [
            {
                "role": "system",
                "content": (
                    f"<conversation_summary>\n{summary_text}\n"
                    f"</conversation_summary>"
                ),
            }
        ] + recent

        return new_messages

    async def _call_with_retry(self, conv_text: str) -> str:
        """Call the LLM to produce a summary, with retry on rate limit."""
        for attempt in range(3):
            try:
                response = await self.client.chat.completions.create(
                    model=settings.planning_model,
                    messages=[
                        {
                            "role": "user",
                            "content": SUMMARIZE_PROMPT.format(
                                conversation=conv_text
                            ),
                        }
                    ],
                    max_tokens=600,
                    temperature=0.1,
                )
                return response.choices[0].message.content or ""
            except RateLimitError:
                if attempt < 2:
                    wait = 2 ** attempt * 5  # 5s, 10s
                    await asyncio.sleep(wait)
                else:
                    # Last resort — return a generic summary
                    return (
                        "[Summary unavailable due to rate limiting. "
                        "Recent messages retained.]"
                    )
            except Exception as e:
                return f"[Summary generation failed: {e}]"
        return "[Summary unavailable]"
