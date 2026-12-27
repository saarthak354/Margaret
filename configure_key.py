"""Set Margaret's server-only Gemini credential without echo or shell history."""

import getpass
import os
import re
import sys
from pathlib import Path

from dotenv import set_key

if __name__ == "__main__":
    if not sys.stdin.isatty():
        sys.exit("Run this command in an interactive terminal.")
    target = Path(__file__).resolve().with_name(".env")
    if target.is_symlink():
        sys.exit("Refusing to update a symlink.")
    value = getpass.getpass("Paste the Margaret Gemini API key (hidden): ").strip()
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{20,512}", value):
        sys.exit("Invalid key format. Nothing saved.")
    target.touch(mode=0o600, exist_ok=True)
    if os.name == "posix":
        target.chmod(0o600)
    set_key(str(target), "GEMINI_API_KEY", value)
    print("Saved to .env. Restart the Margaret server.")
