# SIFO Education: SQLite-Git Orchestration and Listening/TTS Architecture

## Non-negotiable platform constraints

- SQLite is the only operational database. Do not introduce PostgreSQL, MySQL, Redis, or another database service.
- The application must run on GNU/Linux distributions with Python support, including Debian, Ubuntu, Linux Mint, Fedora, Arch, and openSUSE.
- LAN-first operation: the school server stores the database and media locally; student devices access it through the web application.
- Core form and exam workflows must remain usable without an internet connection.
- TTS audio is generated locally. Do not silently fall back to remote/cloud speech APIs or placeholder recordings.

## SQLite + Git orchestration

SQLite remains the source of truth for live application transactions. Git is a versioning, integrity, and recovery layer; it is not queried as the live database and must never be required for every page request.

Use the established SIFO-style separation of concerns:

1. **Main event ledger**: append-only records for significant application events (form/question changes, publication, assignment changes, submission lifecycle, grade changes, audio generation and replacement).
2. **Coding/decision ledger**: schema/runtime decisions and migration notes for the orchestrator itself.
3. **Working-session/change ledger**: operational work sessions, changed artifact manifests, test results, and recovery metadata.

Each ledger is a SQLite database in its own local Git vault. An outbox records pending events; deterministic event IDs make replay idempotent. A synchronizer drains outboxes into the main ledger. Snapshot jobs use SQLite's backup API (not raw copying of a live WAL database), run integrity checks, create compressed snapshots, and commit snapshots/manifests to the appropriate Git vault. The sync process must tolerate offline operation, interrupted commits, duplicate delivery, and concurrent application writes.

### Safety rules

- Never put student passwords, session secrets, access tokens, or unnecessary personal data in Git history.
- Do not commit the live database file, WAL/SHM files, student submissions, or generated student-specific data to a public repository.
- Git vaults containing student records must be private and access-controlled; preferably store only redacted event metadata and encrypted backups where policy permits.
- A Git failure must not block exams, answer submission, or TTS playback. Queue work locally and retry.
- Use SQLite transactions, stable event UUIDs, schema versioning, checksums, and restore tests.
- Provide retention controls and an explicit administrator-controlled backup/restore workflow.

## Listening assessment data model

Listening is a first-class question/media type, not an ordinary question with a pasted URL.

A listening passage owns:
- title, language/locale, transcript, instructions, and optional difficulty/level;
- one or more generated audio assets, voice metadata, engine/version metadata, format, duration, checksum, and generation status;
- optional dialogue turns, each with speaker identity, text, locale, voice, rate, pitch, and pause settings;
- one or more linked listening questions.

Listening questions reuse the normal scoring/response system and support:
- multiple choice, multi-select, true/false, short answer, and fill-in-the-blank;
- answer keys, points, explanations, and optional transcript visibility policy;
- passage-level playback limits, replay policy, playback speed policy, and exam availability rules.

The student exam player must preload or progressively buffer audio from the school server, expose accessible play/pause/replay controls, preserve the configured replay limit server-side, and work on LAN without internet access.

## Local multilingual TTS

Implement a provider interface rather than coupling the UI to a single engine. The first supported local engine should be Piper TTS, subject to confirming the selected voice/model licenses and compatibility with the deployment Python version. Voice/model packages are provisioned separately and cached locally; they are not downloaded during an exam.

Required capabilities:
- English voice catalogue with locale/voice metadata (for example en-US and en-GB where compatible voices are installed).
- Additional languages only when a compatible local voice is installed and its license is recorded.
- Multi-speaker dialogue: each turn can select a distinct voice; synthesize turns independently and concatenate with controlled pauses.
- Adjustable speech rate and supported voice parameters; report unsupported controls honestly.
- Preview, regenerate, waveform/duration metadata, and deterministic asset checksums.
- Audio formats suitable for browsers (WAV source plus optional OGG/MP3 conversion only when a local encoder is installed).
- Clear readiness diagnostics: engine binary/package, model files, license metadata, writable media directory, and successful synthesis test.
- No fake audio, remote fallback, or claim of offline readiness until an actual local synthesis smoke test passes.

## Implementation sequence and acceptance gates

1. Add schema and migrations for listening passages, dialogue turns, TTS voice catalogue, and audio assets.
2. Add provider abstraction and Piper adapter with a local synthesis smoke test and license manifest.
3. Add teacher UI for passage authoring, voice assignment per dialogue turn, audio preview, and question linking.
4. Add student listening player with server-enforced replay policy and objective scoring.
5. Add orchestration ledgers, outbox, idempotent sync, SQLite-safe snapshots, Git commit integration, and restore tooling.
6. Add tests for permissions, audio ownership, replay enforcement, multi-select scoring, offline media delivery, outbox retry, duplicate event handling, backup integrity, and restore.
7. Run Django checks, migration checks, full test suite, and CI. Verify an actual local TTS generation and LAN listening exam before calling the feature complete.

## Definition of done

- No external database service is required.
- Listening audio is generated by an installed local TTS engine and remains playable with internet disconnected.
- Multiple speakers can use different installed English voices in one dialogue.
- Teacher can attach listening questions and publish them to a class.
- Student can complete and submit the listening assessment; scoring and replay limits are tested.
- SQLite integrity and backup/restore checks pass.
- Git orchestration is resilient to offline periods and does not block the live application.
- CI passes and the release notes distinguish automated tests from hardware/LAN acceptance tests.
