"""Download public speech models once, then run offline from this directory."""

import subprocess
from pathlib import Path

for repo, prefix, files, target in [
    (
        "Systran/faster-whisper-base.en",
        "",
        ["model.bin", "config.json", "tokenizer.json", "vocabulary.txt"],
        "models/base",
    ),
    (
        "rhasspy/piper-voices",
        "en/en_GB/alba/medium/",
        ["en_GB-alba-medium.onnx", "en_GB-alba-medium.onnx.json"],
        "models",
    ),
]:
    Path(target).mkdir(parents=True, exist_ok=True)
    for name in files:
        dest = Path(target) / name
        if not dest.exists():
            temp = dest.with_suffix(dest.suffix + ".part")
            subprocess.run(
                [
                    "curl",
                    "-fL",
                    "--retry",
                    "3",
                    "-o",
                    str(temp),
                    f"https://huggingface.co/{repo}/resolve/main/{prefix}{name}",
                ],
                check=True,
            )
            temp.replace(dest)
