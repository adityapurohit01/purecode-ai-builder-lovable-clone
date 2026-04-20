"""
config.py — Application settings loaded from .env file.
Uses pydantic-settings for typed, validated configuration.
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Central configuration for the Lovable Clone agent."""

    # ── NVIDIA NIM credentials ──────────────────────────────────
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"

    # ── Model selection ─────────────────────────────────────────
    planning_model: str = "nvidia/nemotron-3-super-120b-a12b"
    coding_model: str = "nvidia/nemotron-3-super-120b-a12b"

    # ── Sandbox ─────────────────────────────────────────────────
    sandbox_root: str = "./sandbox"

    # ── Context management ──────────────────────────────────────
    max_tokens_before_summary: int = 80000

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


# Module-level singleton — import this everywhere
settings = Settings()
