# Margaret • Morning care

A local practice conversation with a fictional 82-year-old resident who has mild memory loss and does not want a shower. The aim is to understand her concerns and respect her choice. A refusal is a valid outcome.

## Run

This edition targets modern desktop browsers on macOS, Windows and Linux. Use 64-bit Python 3.12, curl, a microphone and speakers. The local speech engine needs compatible native packages and runs on CPU. No Apple-specific frameworks or dedicated GPU are required. Use one server worker. The voice flow was exercised in Chromium on Apple Silicon using synthetic input. Physical microphones, other browsers and other operating systems still need verification.

On macOS or Linux, run these commands in the extracted Margaret folder.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python setup_models.py
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

On Windows, use these commands in PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe setup_models.py
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open http://127.0.0.1:8000 in a modern browser. No node build, accounts, credentials or .env file are needed. Initial setup downloads roughly 210 MB of model files plus dependencies. Later runs need just the environment and server command. The browser and server run on the same machine. Do not expose the development server publicly.

## Hands-free conversation

1. Open the app on localhost, select **Hands-free** and allow microphone access. Speak once the display says Listening.
2. Pause for about 0.7 seconds to send. The microphone track is disabled while the server processes the turn and the reply plays. The app listens again after playback. You cannot interrupt Margaret by speaking in this mode.
3. Select **Stop mic** to discard an unfinished recording and release the microphone. Switching tabs or requesting a break also stops capture. The 29-second recording limit includes time spent waiting. A silent window closes hands-free mode without sending.
4. For longer pauses, open **Practice guide** and check **Allow longer pauses**. This increases the silence limit to 1.3 seconds for this page. Use **Tap to speak** for full manual control. This detector uses sound level and duration. It can mistake background sound for speech or miss quiet voices. Use **Type** if microphone access fails.

The browser uses Web Audio and MediaRecorder. The voice endpoint still accepts full-reply requests. The new player requests one WAV sentence at a time and downloads the next during playback. A single-sentence reply has no head start. Network speed, CPU and browser audio policy affect timing.

## Live transcription

When recording begins, the browser holds the complete recording and sends growing audio fragments to local Whisper. These partial requests are read-only. The draft is tentative and can change when more speech arrives. Short turns and slower computers may finish before a draft appears.

Only a completed turn can add messages, trigger a trainer handoff or enter feedback. If you stop the mic, request a break or leave the page, pending draft requests are cancelled and their results ignored. Local inference already running can take time to finish. A manual break explicitly stops the simulation.

An early pause can start a full-quality transcription while the detector continues listening. Resuming speech invalidates the candidate. At the final turn, the server checks a short-lived receipt against the session version, audio prefix and trailing sound. If it cannot confirm a match, it transcribes the whole recording. Unsupported partial containers and preview request failures also fall back to the complete recording. There is no server-side transcript store for partial results.

The default model is base.en with CPU int8 inference and two threads per worker. One speculative worker lets the final turn bypass an outdated preview. Parallel inference may raise CPU and memory use. Use a single web server worker.

## Try a session

- Use only fictional examples. Click the small speaker to hear Margaret's opening, then **Tap to speak**. Allow the microphone, speak one turn, then **Stop & send**. Recording stops automatically after 29 seconds. The first reply may take longer while models load.
- Try “My name is Sarah”, “Hurry up, we have to shower now”, then “I'm sorry. There's no rush.” Ask what worries her. Offer privacy and suggest coming back after tea. Ask “What did we agree on?”
- Select **End & review** to see feedback and clear the session. Start another session and say “I feel overwhelmed, I need a break.” The training assistant ends role play and asks you to speak to a trainer. The break button works without a microphone and discards an active recording.
- **Type** works if the microphone is unavailable. If autoplay is blocked, press the speaker beside a reply. Check local sound settings and the model download if silent. A local browser voice can substitute if available.

## How it works

The browser uses MediaRecorder and a same-origin client. FastAPI validates WAV, WebM, Ogg or MP4 input (4 MiB, 30 seconds). PyAV resamples to mono 16 kHz. Faster Whisper base.en transcribes on CPU. The scenario in backend/conversation.py derives trust, previous offers and feedback from the session turns. Piper synthesises the reply. A dialogue exchange is stored as one version-checked pair. The assistant stops on recognised distress and the server rejects subsequent practice turns. With no assessable student turn, the review gives no score.

Reuse from [VoiceBrief](https://github.com/saarthak354/VoiceBrief/tree/c2951526189f994d050bc93cbb4b83092be5d64a) includes the audio pipeline, lazy model loading, temporary session design and fetch client adapted to browser JavaScript. The original TypeScript helper, limiter and Gemini helper in the repository are not part of the active dialogue path. No Gemini calls are made.

## Privacy and limits

No database or persistent recording library. Uploads may temporarily spool to disk during processing. Turns live in process memory until review, deletion, restart or expiry (15 idle minutes by default, pruned on access or session creation). Reloading starts a new session. The server uses opaque session IDs, with no authentication. Use locally with fictional content only.

The rules match English wording, not vocal emotion. Unfamiliar phrases, negation, names, noise and accents can cause errors. The simulation may repeat itself or miss distress. Use the break button and contact a trainer directly if needed. The app does not alert anyone, diagnose distress or grade clinical competence. Maximum 50 student turns. Local inference uses no paid API requests. Electricity and hardware are excluded.

## Testing the browser voice loop

With the server running and both speech models installed, use a second terminal. Playwright is an optional test dependency. Activate a Python environment and run the following from the project folder.

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/browser_voice.py http://127.0.0.1:8000
```

The test feeds four fictional Piper LJ Speech clips from tests/audio through a Web Audio stream in place of a microphone. It exercises the browser recorder, real upload, Whisper, session logic, sentence playback, replay and trainer handoff. It checks the microphone track during playback and on release, including permission cancellation. No physical microphone is requested. The demo video predates the hands-free and draft features. The browser test also checks that partial speech can appear before the recording ends and that cancelling a draft cannot trigger a handoff.

Logged delays are estimates in milliseconds from the last non-silent input sample to the first non-silent playback block. Detection includes the pause and recorder finalization. Processing includes upload, inference and browser playback startup. The manual case deliberately waits about 900 ms before clicking send. These measurements exclude device and speaker latency.

## Checks and credits

Run `python -m pytest -q` after setup. With optional Node 24, run `node --test tests/turns.test.mjs` for simulated browser checks. The speech integration test uses synthetic audio and skips without the models. Browser demo uses synthetic student audio through the recorder, with the local service's responses and edited screen captures. No real student or resident participated.

- [Whisper base.en](https://huggingface.co/Systran/faster-whisper-base.en) via faster-whisper.
- [Piper Alba](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_GB/alba/medium/MODEL_CARD) by the Piper project, based on [University of Edinburgh speech data](https://datashare.ed.ac.uk/handle/10283/3270), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Generated speech uses an adjusted reading speed.
- Demo narration and student voice use Piper [LJ Speech](https://keithito.com/LJ-Speech-Dataset/). The fictional portrait was AI-generated. Model weights and runtime packages are downloaded separately.

## Optional Live practice room

The original offline page remains at /. Install the additional dependencies in the same Python environment and download the local English Moonshine Medium Streaming model once.

```sh
python -m pip install -r requirements-live.txt
python setup_live.py
python configure_key.py
```

Run setup_live.py again if you previously installed Small. The room now requires the Medium Streaming English model. The original Whisper page does not require Moonshine.

The room waits for 1.7 seconds of quiet after short or unfinished fragments. Completed sentences of at least five words can finish after 1.3 seconds, or 1.05 seconds for questions. Resumed speech resets the timer. It keeps showing drafts while you speak. Only completed turns trigger assessment and local dialogue. Gemini Live keeps its 1.7-second automatic detector. At an earlier local boundary the server signals the end of the audio stream and subsequent microphone audio reopens it. Longer pauses can still separate turns. Use the break button to stop immediately, including when speech recognition misses a request.

Skip configure_key.py to use local Moonshine + Piper only. For cloud use, create a dedicated key in Google AI Studio. Check project billing and quota before use. The hidden prompt stores it in the ignored root .env. Never paste credentials into the frontend, an issue or a source archive. Restart the server after changing .env. On Windows substitute .venv\\Scripts\\python.exe for python. Visit /room.html at 127.0.0.1 or localhost.

With Gemini Live selected, microphone audio is sent to Google while the room is active. A parallel local recogniser supplies the evidence for feedback. Google transcripts are for comparison and may differ. Interruptions depend on Google speech detection. With additional coaching enabled, the local student transcript also goes to Gemini after review. Free tier availability depends on the project and models. Model names and voice can be overridden in .env. If Gemini cannot connect or disconnects, the room switches to Moonshine and Piper, cancels pending playback and disables cloud coaching for the session. A turn in progress may need repeating. Start a new session to reconnect. Only use fictional examples.

A completed distress cue or manual break stops practice and directs the student to a trainer. Speech recognition and rules can miss distress. No person is alerted. The downloadable reflection includes excerpts, so keep it private. The room times out after ten minutes. Run one server worker. Local testing covered macOS Chromium and synthetic input. Windows and Linux require supported Moonshine wheels. The original offline dependencies stay separate.

Moonshine is preloaded once per server process during startup. Each room creates a separate stream and transcript using the loaded model. Native model operations are serialized for safe sharing, so simultaneous rooms can contend for inference time. Closing a room frees its stream. Server shutdown frees the model. If the optional model is unavailable, the original offline page still starts. Preloading improves conversation startup and does not change recognition accuracy or remove the microphone permission and Gemini connection delays.

Moonshine uses 28 fixed fictional name and care-term hints from backend/vocabulary.py, applied once during model preload with a decoding boost of 0.5. The vocabulary is shared across rooms and never updated from their transcripts. To compare against recognition without hints, set MOONSHINE_VOCABULARY_HINTS=0 and restart the server. Leave it unset or set it to 1 to enable hints. Hints influence decoding and do not replace words in the resulting transcript.
