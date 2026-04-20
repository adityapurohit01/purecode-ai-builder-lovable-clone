"""
agent/planning_agent.py — Structured project planning via LLM.

Takes a natural-language product request and produces a JSON project
plan including directory structure, tech stack, modules, and
implementation order.  Uses NVIDIA NIM (OpenAI-compatible) with the
planning model specified in config.
"""

import json
import asyncio
from openai import AsyncOpenAI, RateLimitError
from config import settings

# ── System prompt for the planning agent ────────────────────────
PLANNING_SYSTEM_PROMPT = """You are a senior software architect AND UI/UX designer specializing in modern, visually stunning web applications.

Your task is to analyze a user's product request and produce a detailed implementation plan for a BEAUTIFUL, premium-quality website.

OUTPUT FORMAT — You MUST respond with a JSON object matching this exact schema:
{
  "project_name": "kebab-case-name",
  "description": "one sentence description",
  "tech_stack": ["React", "Vite", "Tailwind CSS", "..."],
  "directory_structure": {
    "src/": {
      "components/": ["Hero.jsx", "Features.jsx"],
      "hooks/": ["useScroll.js"],
      "styles/": ["globals.css"],
      "App.jsx": null,
      "main.jsx": null
    },
    "public/": {},
    "package.json": null,
    "vite.config.js": null
  },
  "modules": [
    {
      "name": "Hero",
      "files": ["src/components/Hero.jsx"],
      "description": "Full-screen hero with gradient overlay, large heading, and CTA button",
      "dependencies": []
    }
  ],
  "design_notes": "Dark theme with indigo-to-purple gradient. Use Poppins font. Glassmorphism cards.",
  "implementation_order": ["package.json", "vite.config.js", "src/main.jsx", "..."],
  "open_questions": []
}

RULES:
- Prefer React + Vite + Tailwind for frontend apps (fast, modern, no backend needed)
- Keep scope realistic for a 1-2 hour implementation
- List files in dependency order (config before components)
- No markdown, no explanation — pure JSON only
- ALWAYS include a "design_notes" field describing the visual theme, color palette, fonts, and UI style
- Plan for VISUALLY STUNNING websites: gradient backgrounds, high-quality images, animations, shadows, modern typography
- Include Google Fonts (Inter, Poppins, or Playfair Display) in the tech stack
- Plan for components that are rich and detailed, NOT minimal skeletons"""


class PlanningAgent:
    """Generate and refine structured project plans via LLM."""

    def __init__(self):
        self.client = AsyncOpenAI(
            base_url=settings.nvidia_base_url,
            api_key=settings.nvidia_api_key,
        )
        self.model = settings.planning_model

    async def create_plan(self, user_request: str) -> dict:
        """
        Generate a structured project plan from *user_request*.

        Returns the parsed JSON plan dict.
        Raises ``ValueError`` if the LLM output is not valid JSON.
        """
        messages = [
            {"role": "system", "content": PLANNING_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Plan this project:\n\n{user_request}",
            },
        ]

        raw = await self._call_with_retry(messages)
        return self._parse_json(raw)

    async def refine_plan(self, original_plan: dict, user_feedback: str) -> dict:
        """
        Refine *original_plan* based on *user_feedback*.

        Returns the updated plan dict.
        """
        messages = [
            {"role": "system", "content": PLANNING_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Original plan:\n{json.dumps(original_plan, indent=2)}\n\n"
                    f"User feedback: {user_feedback}\n\n"
                    f"Produce an updated plan incorporating the feedback:"
                ),
            },
        ]

        raw = await self._call_with_retry(messages)
        return self._parse_json(raw)

    # ── Private helpers ─────────────────────────────────────────

    async def _call_with_retry(self, messages: list[dict]) -> str:
        """Call the LLM with exponential backoff retry on rate limit."""
        for attempt in range(3):
            try:
                response = await self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=2000,
                    temperature=0.2,
                )
                return response.choices[0].message.content.strip()
            except RateLimitError:
                if attempt < 2:
                    wait = 2 ** attempt * 5  # 5s, 10s
                    print(f"⏳ Rate limited. Waiting {wait}s...")
                    await asyncio.sleep(wait)
                else:
                    raise

    @staticmethod
    def _parse_json(raw: str) -> dict:
        """
        Parse JSON from LLM output, stripping markdown fences if present.

        Handles:
        - `````json\\n{...}\\n```````
        - ``````\\n{...}\\n```````
        - Plain JSON
        """
        text = raw.strip()

        # Strip markdown code fences
        if text.startswith("```"):
            lines = text.split("\n")
            # Remove first line (```json or ```)
            lines = lines[1:]
            # Remove last line if it's ```
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()

        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise ValueError(
                f"Planning agent returned invalid JSON: {e}\n\n"
                f"Raw output:\n{raw[:1000]}"
            )
