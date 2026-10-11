
"""
Gemini client configuration for Yojana Mitra.

Loads GEMINI_API_KEY from api/.env and creates a reusable
Google Gen AI client.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai


# ------------------------------------------------------------
# Project paths
# ------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]
ENV_PATH = BASE_DIR / "api" / ".env"


# ------------------------------------------------------------
# Load environment variables
# ------------------------------------------------------------

load_dotenv(dotenv_path=ENV_PATH)

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

if not API_KEY:
    raise RuntimeError(
        "GEMINI_API_KEY was not found.\n"
        f"Expected environment file: {ENV_PATH}\n"
        "Check that api/.env contains GEMINI_API_KEY=your_api_key"
    )


# ------------------------------------------------------------
# Gemini client
# ------------------------------------------------------------

client = genai.Client(api_key=API_KEY)


# ------------------------------------------------------------
# Optional configuration diagnostic
# ------------------------------------------------------------

def check_configuration():
    """
    Check local Gemini configuration without making an API request.

    Returns:
        dict: Configuration status. The API key itself is never returned.
    """
    return {
        "env_file_exists": ENV_PATH.is_file(),
        "api_key_configured": bool(API_KEY),
        "client_initialized": client is not None,
    }


if __name__ == "__main__":
    print("Gemini client configuration:")
    for key, value in check_configuration().items():
        print(f"{key}: {value}")
