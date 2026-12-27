"""VoiceBrief's environment settings, reduced to the shared services."""
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "tiny.en")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "900"))
CORS_ORIGINS = os.getenv(
    "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
).split(",")
MAX_AUDIO_BYTES = 4 * 1024 * 1024
MAX_AUDIO_SECONDS = 30


@lru_cache(maxsize=1)
def get_gemini_client():
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is required for Gemini calls.")
    from google import genai
    from google.genai import types

    return genai.Client(api_key=key, http_options=types.HttpOptions(
        timeout=8000, retry_options=types.HttpRetryOptions(attempts=1)
    ))
