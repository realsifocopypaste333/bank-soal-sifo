# Offline listening and neural TTS

SIFO listening passages are stored in the school SQLite database. Generated WAV files are kept in local media storage and served through an authenticated assignment endpoint, not a public media URL.

## Engine and license

The first supported engine adapter is [OHF-Voice Piper](https://github.com/OHF-Voice/piper1-gpl), a local neural TTS engine distributed under GPL-3.0. The app imports it only when a teacher generates audio; it is not mandatory for normal Django startup or exam-taking. If distributing Piper with SIFO, satisfy its GPL-3.0 obligations. Each voice model has its own model card and license; review that license before use.

The [Piper voice catalogue](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/VOICES.md) includes English (US/UK) and many other locales. Both the voice model and adjacent `.onnx.json` configuration must be installed. Voice models are provisioned before an exam; students do not download models and no cloud fallback is used.

## Provisioning on Linux

```sh
. .venv/bin/activate
python -m pip install piper-tts
mkdir -p models/piper
python -m piper_tts.download_voices --data-dir models/piper en_US-lessac-medium
```

Repeat for each selected voice, including an en_GB voice for British English. Preserve each voice's model card and license. After provisioning, disconnect the server from the internet and run synthesis again to verify offline operation.

Set the voice directory in `.env` if needed:

```dotenv
SIFO_TTS_VOICE_DIR=/absolute/path/to/bank-soal-sifo/models/piper
```

## Create a listening passage

1. Sign in as an administrator and open Django Admin.
2. Create a Form and an Assignment for the target classroom.
3. Create a Listening Passage linked to that Form. Set locale, transcript visibility and replay limit (1–20).
4. Add ordered Listening Segments. Each segment has a speaker label, script, voice model filename relative to the configured voice directory, speech rate (0.5–2.0), and pause after the segment.
5. Generate the audio:

```sh
python manage.py sifo_tts_generate PASSAGE_ID
```

The command loads each local ONNX voice, synthesizes each segment, concatenates compatible WAV streams with pauses, stores the resulting WAV and its SHA-256. It fails closed if Piper, a voice model, its config, or valid audio output is missing. No prerecorded placeholder or remote service is substituted.

## Multi-speaker constraints

Use one voice model per segment to make dialogue speaker changes explicit. The current WAV combiner requires every selected voice to output the same channel count, sample width, sample rate and compression format. It rejects incompatible models rather than silently producing damaged audio. Speech rate is controlled per segment using Piper's `length_scale`.

## Student access and replay policy

Students must be logged in, enrolled in the assigned class, and within the assignment availability window. The explicit playback-start endpoint increments a server-side counter and issues a short-lived token. Browser byte-range requests reuse that token and do not consume extra attempts. The player invalidates the token when playback ends; new playback starts consume another attempt. Expired or invalid tokens are rejected. Transcript visibility can be hidden, shown after submission, or always shown. The browser's audio controls are only a convenience; the server is the authority for replay limits. The protected audio endpoint supports HTTP byte ranges for seeking.

## Operational checks

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python manage.py sifo_tts_generate PASSAGE_ID
sha256sum var/media/listening/generated/*.wav
```

For a fully offline deployment, back up the selected `.onnx` models, `.onnx.json` files, model cards/licenses, generated WAV files, and the Django database. Do not commit model weights, audio, student recordings, or private student data into Git.
