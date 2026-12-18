# SIFO Education Forms & LMS

A lightweight, open-source Django platform for school forms, quizzes and classroom assignments. It uses **SQLite only** by default and is designed to run on Linux distributions with Python 3.11+.

## Platform and database

- Linux distributions: Debian, Ubuntu, Linux Mint, Fedora, Arch, openSUSE and other distributions with a supported Python 3.11+ runtime.
- Database: SQLite 3 (local file database); no PostgreSQL, MySQL, Docker or external database service required.
- LAN access: supported. Bind the development server to `0.0.0.0` and add the server's LAN address to `ALLOWED_HOSTS`.
- UI language and timezone defaults: Indonesian / Asia Jakarta.

SQLite is ideal for a lightweight single-server or small-school deployment. SQLite permits many readers but serializes writes; for a very large school with heavy simultaneous exam submissions, load-test the target hardware and consider the concurrency limit before production use.

## User roles

- **Administrator:** manages user profiles and roles, teachers, students, classrooms, subjects, enrollments, forms, assignments and submissions through Django admin.
- **Teacher:** sees assigned classes, creates forms/quizzes, prepares class assignments, sets availability and deadlines, and reviews submissions.
- **Student:** sees only enrolled classes and published assignments, submits answers, and views automatic quiz scores.

New self-registered accounts are always students. Administrators assign teacher/admin roles and class memberships. Superusers and Django staff accounts are treated as administrators.

## Education features

- Classrooms with class code, academic year, homeroom teacher, teaching staff, subjects and student enrollment.
- Subject catalogue with assigned teachers.
- Unique class/student enrollment records.
- Forms associated with a classroom and subject.
- Assignments connected to a class, subject and form/quiz.
- Assignment publication, availability date, deadline and attempt limit.
- Student submissions linked to their account.
- Automatic scoring for objective quiz answers.
- Role-aware dashboards and access checks for classroom and assignment pages.

## Form and quiz features

- Shareable published form URLs.
- Short answer, paragraph, multiple choice, checkbox, dropdown, linear scale and date questions.
- Required questions, options, point values and answer keys.
- Response review and basic quiz score display.

## Install on Linux

Install Python and venv using your distribution's package manager. On Debian/Ubuntu:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip
```

Clone and set up the application:

```bash
git clone https://github.com/realsifocopypaste333/bank-soal-sifo.git
cd bank-soal-sifo
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py check
python manage.py test
```

Start for local-only access:

```bash
python manage.py runserver 127.0.0.1:8000
```

## Access from other devices on your LAN

Edit `.env` on the server. Replace the example address with the server's actual LAN IP:

```dotenv
SECRET_KEY=use-a-long-random-secret
DEBUG=1
ALLOWED_HOSTS=127.0.0.1,localhost,192.168.1.20
CSRF_TRUSTED_ORIGINS=http://192.168.1.20:8000
```

Start listening on all network interfaces:

```bash
python manage.py runserver 0.0.0.0:8000
```

From another device on the same LAN, open `http://192.168.1.20:8000/` (use your server IP). If enabled, allow TCP port 8000 only on the trusted LAN in the host firewall. Do not expose Django's development server directly to the public internet.

Open `/admin/` to manage users and roles. Open `/academic/` to manage classes and subjects. New public registrations are students by default.

## Production and security notes

- Set a unique, long `SECRET_KEY`, `DEBUG=0`, correct `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.
- Put the app behind a production WSGI server and HTTPS reverse proxy; do not use `runserver` for internet-facing production.
- Keep the SQLite database and backups on persistent storage with restrictive filesystem permissions. Back up the database before upgrades and test restores.
- Configure secure cookies, email, privacy/retention policy, rate limits and audit logging before handling real student records.
- Do not place the SQLite database on a network share/NFS as a shared multi-server database.

## Checks

```bash
python manage.py check
python manage.py test
python manage.py makemigrations --check --dry-run
```

## Professional roadmap

Drag-and-drop form editing, question banks, conditional sections, file uploads, timed exams, randomized question pools, manual grading, rubric scoring, CSV/XLSX/PDF exports, charts, attendance, announcements, class discussion, gradebook, parent/guardian access, notifications, audit logs and multi-school tenancy.

This repository is a working foundation, not yet a feature-complete Google Forms Pro replacement. Production readiness requires passing CI, deployment acceptance tests, security review, backup/restore drills and real LAN testing.


## Advanced assessment and listening\n\nThe assessment engine now supports question categories and explanations, True/False, essay and fill-in-the-blank questions, checkbox multi-answer scoring, shuffled question order, pass marks and configurable result visibility. See `docs/GITHUB_BENCHMARK.md` for the open-source project comparison and adoption notes.\n\nListening assignments support ordered multi-speaker dialogue segments and real local Piper neural synthesis. Install/provision local voice models before exams; students access protected audio through an assignment endpoint with server-enforced replay limits. Setup and licensing are documented in `docs/LISTENING_TTS.md`. TTS is optional at runtime and never falls back to cloud or placeholder recordings.\n\n## SIFO Multi SQLite-Git Orchestration

The school application database `db.sqlite3` remains separate. SIFO orchestration adds exactly three local SQLite stores:

- `vaults/orchestration/main.sqlite3`: append-oriented event ledger and entity index.
- `vaults/orchestration/coding.sqlite3`: technical notes and decisions.
- `vaults/orchestration/working.sqlite3`: work sessions, bounded file snapshots, and test records.

Each store has its own local Git vault under `vaults/main-orchestration`, `vaults/coding-orchestration`, and `vaults/working-coding`. Coding/Working outbox events retain stable UUIDs; the primary ledger commits before an outbox row is acknowledged. Git remotes are never pulled or pushed automatically. Orchestration is designed to be independent of exam request handling.

Initialize/check locally with:

```sh
python manage.py sifo_git_orchestrator init
python manage.py sifo_git_orchestrator check
python manage.py sifo_git_orchestrator status
python manage.py sifo_git_orchestrator sync
python manage.py sifo_git_orchestrator snapshot-all
```

The optional systemd unit template is `deploy/systemd/sifo-git-orchestrator.service`. Review and adapt its `WorkingDirectory` and virtualenv path before enabling it. Do not enable the daemon until snapshot/restore validation has been reviewed for the deployment.
