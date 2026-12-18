# Bank Soal SIFO — Multi-SQLite + Git Orchestration (SIFO Three-Store)

This project adopts the established three-store SIFO orchestration pattern from `realsifocopypaste333/sifo-super-chat`. The previous generic single-ledger description is superseded by this specification.

## 1. Storage topology

There are **three dedicated orchestration SQLite databases**, in addition to Django's operational school database. The operational school database remains SQLite-only.

| Store | Runtime SQLite file | Responsibility | Local Git vault |
|---|---|---|---|
| Main Orchestration / Event Ledger | `vaults/orchestration/main.sqlite3` | Append-only event journal, entity pointers, coordination, audit, recovery/checkpoint metadata | `vaults/main-orchestration` (snapshot repository: `vaults/orchestration-ledger` may be used only if explicitly configured; one canonical main vault must be selected) |
| Coding Orchestration | `vaults/orchestration/coding.sqlite3` | Technical notes, architecture decisions, fixes, schema/runtime knowledge, searchable project notes, outbox | `vaults/coding-orchestration`; human-readable durable Markdown notes also in `vaults/coding-notes` |
| Working Orchestration | `vaults/orchestration/working.sqlite3` | Real work sessions, file paths, SHA-256 fingerprints, before/after snapshots where bounded, test results, backup/recovery metadata, outbox | `vaults/working-coding` |

The existing Django application database (for users, roles, classes, subjects, forms, questions, assignments, submissions and grades) remains a separate live SQLite database, normally `db.sqlite3`. It is **not** one of the three orchestration stores. Never merge the three orchestration stores into one database.

The Git vaults are local repositories. Runtime SQLite files and their WAL/SHM files are user data and must not be committed into the public application source repository. Git stores verified compressed snapshots, manifests, durable Markdown notes and version history—not live database connections.

## 2. Exact responsibilities and event flow

### Main store — coordination source of truth

- Append-only, immutable event journal with globally unique stable `event_id`.
- Event source, type, entity identifier, canonical JSON payload, created/received timestamps.
- Latest entity pointers and cross-store coordination metadata.
- Audit and recovery/checkpoint manifests.
- Does not duplicate full student transcripts, answer sheets, uploaded media or source files.

Application events include user/role changes, class and subject changes, form/question revisions, publish/unpublish, assignment scheduling, listening passage creation, TTS generation, voice/model changes, audio replacement, student submission lifecycle, grade changes, restore and administrative actions. Student-identifying payloads must be minimized or pseudonymized; credentials and secrets are forbidden.

### Coding store — project knowledge

- Searchable technical notes, design decisions, bugs, root causes, fixes, test findings and migration notes.
- Every durable note has a stable ID and an outbox event.
- Durable human-readable Markdown is committed to `vaults/coding-notes` and the database snapshot to `vaults/coding-orchestration`.

### Working store — actual work history

- Explicit work sessions with project root, goal, status, timestamps.
- Captures actual relative file paths, operation, SHA-256 fingerprints, test outcomes and bounded snapshots of eligible text files.
- Does not pretend a database record itself edited source code. Source code remains in the project worktree.
- Rejects paths escaping the project root; applies per-file and per-session capture limits.
- Publishes events through its own outbox.

### Idempotent outbox synchronization

1. A coding or working transaction writes its domain record and outbox event atomically in that same SQLite transaction.
2. The synchronizer copies the event to Main using the exact same UUID as the idempotency key.
3. Main commits the event under a unique constraint.
4. Only after Main commits does the source outbox row receive its delivered timestamp.
5. A crash between steps 3 and 4 safely replays the same UUID; Main rejects the duplicate without duplicating the event.

Delivery is at-least-once and idempotent. Outbox sync is bounded per tick (default 200 events per source; maximum 2,000). No AI token or network call is needed to record, synchronize, validate or recover events.

## 3. Git snapshots, integrity and coordinated restore

- Open short-lived SQLite connections per operation; always close them.
- Enable WAL, foreign keys, bounded busy timeout and explicit write transactions consistently.
- Use a cross-process file lock for coordinated multi-store backup and restore.
- Use SQLite's online backup API; never copy a live WAL database file as if it were a consistent backup.
- Run `PRAGMA integrity_check` and `PRAGMA foreign_key_check` for every store.
- Record schema version, table row counts, archive SHA-256, SQLite SHA-256, snapshot UUID and creation timestamp.
- Compress each store snapshot using 7-Zip with deterministic documented settings; test archive integrity before Git commit.
- Commit each archive and its manifest to its corresponding Git vault.
- Read the committed archives back from Git and verify hashes.
- Publish one complete checkpoint manifest to the Main Git vault only after all three archives have been verified.
- An incomplete snapshot must never replace the last complete checkpoint.
- Restore validates all three stores, manifests, hashes, archive contents, schema versions, row counts, integrity and foreign keys before replacing any runtime store.
- Preserve existing databases and WAL/SHM files in a recovery-backup directory. Coordinate replacement under an exclusive lock and roll back if post-restore validation fails.
- Normal startup must not silently recreate a missing member of an existing three-store set.

Remote Git push/pull is never automatic. Local Git commits are local recovery/version history, not off-device backups. Any remote synchronization must be an explicit operator action.

## 4. Automatic orchestrator service

Provide a dedicated Linux systemd service named `sifo-git-orchestrator.service`, independent from the Django web worker.

Default maintenance tick: **15 seconds**. Each tick:

1. Safely initialize/migrate the three store schemas.
2. Deliver pending Coding and Working outbox events into Main.
3. Capture eligible real workspace changes for active work sessions (bounded, deterministic capture).
4. Avoid duplicate file records when operation and content hash are unchanged.
5. Run integrity and foreign-key checks.
6. Detect changed store revision tokens.
7. When a changed revision is due, snapshot all three stores as one coordinated checkpoint.
8. Retry failed Git snapshot operations with bounded backoff; failures must not stop exam requests or audio playback.

Default snapshot interval: **900 seconds (15 minutes)** when the store revision has changed. A service must not create identical snapshots on every 15-second tick.

The daemon must use bounded work, short-lived connections, graceful SIGTERM/SIGINT handling and structured logs. No permanent database connection pool, unbounded cache, daemon thread inside Django, or implicit remote Git operation.

The Django application must remain usable if the orchestrator service is stopped or Git is unavailable. Queue local outbox events and retry later.

## 5. GitHub repository cache (optional, separate from the three stores)

When running from a local Git checkout, optionally maintain a bare mirror at `vaults/github-cache/bank-soal-sifo.git`. Seed it from the local repository first; fetch configured `origin` only when reachable. Fetch failure must retain existing refs and objects. Suggested retry interval: six hours. Offline search can access only commits and files already present in the mirror.

This GitHub cache is not a fourth orchestration database and must never be confused with the three-store checkpoint system.

## 6. Commands and operator interface

Implement a Django management command named `sifo_git_orchestrator` with at least:

```bash
python manage.py sifo_git_orchestrator init
python manage.py sifo_git_orchestrator check
python manage.py sifo_git_orchestrator status
python manage.py sifo_git_orchestrator sync
python manage.py sifo_git_orchestrator snapshot-primary
python manage.py sifo_git_orchestrator snapshot-all
python manage.py sifo_git_orchestrator restore
python manage.py sifo_git_orchestrator search-context --query "listening TTS replay policy"
python manage.py sifo_git_orchestrator add-note --project bank-soal-sifo --title "..." --body "..."
python manage.py sifo_git_orchestrator start-work --project-root "$PWD" --goal "..."
python manage.py sifo_git_orchestrator auto-capture --session SESSION_ID
python manage.py sifo_git_orchestrator finish-work --session SESSION_ID
python manage.py sifo_git_orchestrator daemon --interval 15 --snapshot-interval 900
```

Also provide a status/check output that reports each of the four SQLite files (Django application DB plus three orchestration DBs) distinctly, each Git vault's health, pending outbox counts, latest complete checkpoint, and last snapshot errors.

## 7. Listening and multilingual TTS integration

Listening/TTS is part of the school product and must generate orchestration events without storing student audio answers or sensitive student data in public Git history.

Main ledger event types include:
- `listening.passage.created`, `listening.passage.updated`, `listening.passage.published`;
- `tts.voice.catalogued`, `tts.audio.generated`, `tts.audio.verified`, `tts.audio.replaced`;
- `listening.exam.assigned`, `listening.exam.submitted`, `listening.replay.policy.changed`.

Coding ledger stores TTS engine decisions, voice/model license records, supported locale tests, browser compatibility findings and fixes. Working ledger records actual TTS implementation sessions, changed files, synthesis smoke-test results and offline LAN acceptance tests.

TTS engine/model files and generated teacher-owned audio assets live in protected local media/model directories—not in public Git vault snapshots by default. Record safe metadata and hashes. Backups containing private school assets or student data require explicit policy, encryption and restricted local Git vault permissions.

## 8. Listening feature requirements

- Listening passages have transcript, locale, difficulty, instructions and one or more audio versions.
- Multi-turn dialogue supports distinct speaker voices per turn, per-turn locale and rate, and configurable pauses.
- Local Piper TTS is the first target adapter; actual model availability, Python compatibility and each voice/model license must be verified before shipping.
- Voice catalogue must show installed locale/voice/model and license status. English US and UK voices are supported when installed; other languages appear only when compatible local voices are installed.
- Teacher can create, preview, regenerate, save and attach generated audio to listening questions.
- Questions support multiple choice, multi-select, true/false, short answer and fill-in-the-blank with answer keys and points.
- Student player supports play/pause, allowed replay count and playback policy enforced server-side.
- Audio is served from the local school server and works over LAN with internet disconnected.
- No cloud TTS fallback, placeholder audio or claim of offline readiness without a real local synthesis smoke test.
- TTS engine/model downloads happen during administrator provisioning, never during an exam.

## 9. Implementation and acceptance gates

1. Implement and test the exact three-store storage layer, schema versioning, locks and safe initialization.
2. Implement Coding and Working outboxes plus idempotent Main event ingestion.
3. Implement local Git vault management, verified 7-Zip snapshots, complete checkpoint manifests and safe restore.
4. Implement management commands, daemon and systemd unit; prove Git/orchestrator failures do not interrupt Django exams.
5. Add event hooks for academic entities, forms, questions, assignments, listening and grading with data minimization.
6. Implement local multilingual TTS adapter, voice catalogue, multi-speaker dialogue generation and actual audio verification.
7. Implement teacher listening authoring and student playback/submission flows.
8. Add tests for duplicate outbox replay, crash between Main commit and outbox acknowledgement, concurrent writers, snapshot interruption, corrupt archive, restore rollback, path traversal, permissions, TTS licenses, synthesis failure, offline playback and replay limits.
9. Run Django checks, migration checks, full tests and CI. Perform real local TTS and second-device LAN acceptance tests.

## 10. Non-negotiable safety and resource boundaries

- SQLite only; no PostgreSQL, MySQL, Redis or external database.
- Never commit live runtime databases, WAL/SHM files, passwords, tokens, session secrets or student-level answer data to the public source repository.
- Minimize student personal information in the Main event journal.
- Keep snapshots and Git work local by default; no implicit push/pull.
- Use bounded file capture, event batches, snapshot retries and compression resources.
- Git failure must never block the school application.
- Do not report a feature as complete until its implementation, tests and required runtime acceptance checks have passed.
