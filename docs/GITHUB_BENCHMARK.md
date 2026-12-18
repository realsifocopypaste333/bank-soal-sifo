# GitHub project benchmark and SIFO adoption decisions

Research snapshot: 18 December 2026. Star counts are point-in-time popularity signals, not quality or security certification.

| Project | Stars at review | License metadata | Useful patterns | SIFO decision |
|---|---:|---|---|---|
| [SkyCascade/SkyLearn](https://github.com/SkyCascade/SkyLearn) | 673 | MIT | School roles, course/class management, academic grading, dashboards, PDF reports, quiz attempts, randomized question order | Adopt the relevant LMS and assessment capabilities, keeping SIFO's lighter Django + SQLite deployment |
| [tomwalker/django_quiz](https://github.com/tomwalker/django_quiz) | 628 | MIT | Question categories, randomization, attempts, pass marks, explanations, essay marking, result review | Adapt feature concepts into the existing Question/Form models; no wholesale code copy |
| [FOSSEE/online_test](https://github.com/FOSSEE/online_test) | 314 | GitHub API reports NOASSERTION; repository LICENSE describes BSD and CC BY-SA terms | Mature exam workflow, grades, statistics and release-testing practices | Use as a workflow reference only until all code/content licensing boundaries are independently resolved |
| [OHF-Voice/piper1-gpl](https://github.com/OHF-Voice/piper1-gpl) | 6,662 | GPL-3.0 | Local neural TTS, offline synthesis, broad locale/voice catalogue, Python API | Use as an optional local engine; distribute it separately with GPL compliance and review every voice model card |
| [ayutaz/piper-plus](https://github.com/ayutaz/piper-plus) | 254 | MIT code | Multilingual G2P, multi-speaker synthesis, multiple runtimes | Keep as a candidate adapter; do not assume model weights inherit the code license |

## Implemented from this review

- Question categories and explanations.
- True/False, essay and fill-in-the-blank question types.
- Checkbox answer comparison as an unordered set.
- Configurable question randomization and percentage pass mark.
- Result visibility and pass/fail reporting.
- Listening passage with ordered speaker segments, individual local voice-model selection, per-segment rate and pauses.
- Protected listening audio endpoint with server-side replay limits and enrollment checks.
- Offline Piper synthesis command that writes a real WAV and records its SHA-256.

## Deliberately not copied

- PostgreSQL, MySQL, Redis, cloud TTS, or a mandatory Docker deployment.
- Any project source whose license is unclear or whose dependencies would violate the SQLite-only/offline deployment target.
- Voice models without an individually reviewed model card/license.

## Remaining acceptance work

- Human listening-quality review for selected English voices and any Indonesian voices.
- Confirm supported Python/ONNX runtime wheels on Debian, Ubuntu, Fedora, Arch and openSUSE.
- Validate sample-rate compatibility across selected speaker models; current concatenator intentionally rejects incompatible WAV formats instead of silently corrupting audio.
- Exercise replay limits under concurrent requests and verify audio streaming/seek behavior on real LAN clients.
- Complete full backup/restore failure-injection tests for all three orchestration stores.
- Add import/export, question pool sampling, manual essay rubric grading, analytics and accessible timed-exam UX.
