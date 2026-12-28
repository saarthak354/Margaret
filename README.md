# Margaret · Care communication practice

A voice-based training prototype for conversations about consent, dignity and respectful care. Students speak with Margaret, a fictional 82-year-old resident with mild memory loss who is reluctant to shower. Respecting her refusal is a valid outcome.

## Features

- Spoken input and spoken replies, with conversation history.
- Different responses to pressure, patience, reassurance and apologies.
- A manual break button and an automatic pause with trainer guidance when distress is detected.
- Brief feedback on communication, consent and dignity, with empathy feedback in the live room.
- Local operation, plus optional Gemini Live for open-ended conversation.

## Quick start

Use 64-bit Python 3.12, curl and a modern desktop browser. Run commands from the project folder.

Create and activate an environment on macOS or Linux.

```sh
python3 -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell, use the equivalent commands.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe` instead of `python` below.

Install the app and download the speech models once.

```sh
python -m pip install -r requirements-live.txt
python setup_models.py
python setup_live.py
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open [the live practice room](http://127.0.0.1:8000/room.html). Leave Gemini unchecked to practise locally. Use headphones, allow microphone access, and introduce yourself when listening begins.

The [original offline page](http://127.0.0.1:8000) also offers typing, manual recording, hands-free input and replay. For that page alone, install `requirements.txt` and skip `setup_live.py`.

## Optional Gemini Live

Stop the server, run `python configure_key.py`, and enter your own Gemini API key at the hidden prompt. Restart the server and select **Use Gemini Live** in the practice room. Credentials stay in the ignored `.env` file. Model overrides are documented in `.env.example`.

Cloud mode sends microphone audio to Google. Additional coaching is separately optional and sends the student transcript after practice. Quota or connection failures switch the room to local dialogue and Piper. An interrupted turn may need repeating.

## Architecture

| Mode | Recognition | Conversation | Voice |
|---|---|---|---|
| Live room with Gemini | Moonshine Medium alongside Gemini | Gemini Live | Gemini native audio |
| Local live room | Moonshine Medium | Scenario rules | Piper |
| Original offline page | Whisper Base.en | Scenario rules | Piper |

FastAPI serves the browser UI and session APIs. Moonshine preloads once per server process, with separate streams for each conversation. Completed fragments are joined before local dialogue or assessment. Adaptive silence detection waits approximately 1.05–1.70 seconds. Run one server worker.

`backend/` contains speech, dialogue, safety and feedback logic. `frontend/` contains both browser interfaces. `tests/` includes unit tests and synthetic speech fixtures.

## Try the scenario

Introduce yourself, ask what worries Margaret, and offer warmth or privacy. Compare “Hurry up, we have to shower now” with “There is no rush. What would you prefer?” Use **End & review** for feedback, or **I need a break** to stop immediately.

## Limitations and privacy

Use fictional examples only. This is a training prototype, not a validated assessment or distress-detection system. Recognition can miss names, accents and distress cues. The app directs students to a trainer but never contacts one. Long pauses can separate turns, and local dialogue can repeat.

Sessions are held in memory. Downloads of feedback contain transcript excerpts. Local operation has no API fees. Gemini costs and quotas depend on the selected model and account. Keep the server on localhost.

Testing used macOS Chromium and synthetic speech. Windows, Linux and physical microphone behaviour need further validation. The submitted three-minute demo shows the original offline workflow.

## Development and credits

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
node --test tests/turns.test.mjs
```

Node is optional for JavaScript tests. See `tests/browser_voice.py` for optional Playwright coverage.

Adapted audio and session components from [VoiceBrief](https://github.com/saarthak354/VoiceBrief). Speech uses Whisper, Moonshine and Piper. Piper's [Alba voice](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_GB/alba/medium/MODEL_CARD) uses University of Edinburgh data under CC BY 4.0. Synthetic demo speech uses the LJ Speech voice. The resident portrait was AI-generated. Model files are downloaded separately.
