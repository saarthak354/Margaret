# Margaret

An audio-first care communication practice prototype. Margaret is a fictional
82-year-old resident who is reluctant to shower. The app is designed for
training conversations about consent, dignity, patience and choice.

## Current slice

This first implementation reuses the strongest VoiceBrief foundations:

- bounded audio decoding through FFmpeg libraries
- lazy, thread-safe local Whisper transcription
- temporary in-memory sessions with expiry
- a shared structured Gemini helper for the next conversation layer
- a small FastAPI API with no resident or student data persistence

## Run the backend

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn backend.main:app --reload
```

Set `WHISPER_MODEL_SIZE=models/whisper` when using the downloaded local model.
For a first run without a local model, `faster-whisper` can download the model
named in `.env` automatically.

## Test

```bash
pytest -q
```

No real student or resident data belongs in this repository.
