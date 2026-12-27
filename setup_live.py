"""Download the English streaming recogniser for the optional Live room."""

from pathlib import Path

from moonshine_voice import ModelArch
from moonshine_voice.download import download_model_from_info, find_model_info

root = Path(__file__).resolve().parent / "models" / "moonshine"
root.mkdir(parents=True, exist_ok=True)
directory, _ = download_model_from_info(
    find_model_info("en", ModelArch.MEDIUM_STREAMING), cache_root=root
)
(root / "location.txt").write_text(Path(directory).relative_to(root).as_posix())
print("Moonshine ready.")
