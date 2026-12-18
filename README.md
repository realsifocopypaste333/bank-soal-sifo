# SIFO Question Bank

A Django-based form and quiz builder inspired by Google Forms, built for the SIFO ecosystem.

## Included in this starter release
- Account registration and login.
- Owner dashboard for creating and managing forms.
- Public share links for published forms.
- Question types: short answer, paragraph, multiple choice, checkboxes, dropdown, linear scale, and date.
- Required questions, question descriptions, and answer options.
- Quiz answer keys and automatic scoring for supported objective questions.
- Response collection and owner-only response review.
- Django admin, SQLite development database, and responsive Indonesian interface.
- Initial database migration and GitHub Actions CI workflow.

## Quick start
Python 3.11+ recommended.

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000/, register an account, create a form, add questions, and publish it to get a shareable URL.

Run automated tests with `python manage.py test`.

## Production checklist
- Set a strong random SECRET_KEY and DEBUG=0.
- Configure ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS.
- Use PostgreSQL and a production WSGI/ASGI server.
- Configure HTTPS, secure cookies, backups, and email delivery.
- Review privacy, retention, abuse protection, and rate limiting before public launch.

## Roadmap
Collaborative editing, drag-and-drop question ordering, conditional sections, file uploads, response exports (CSV/XLSX), charts, themes, timers, question banks, and richer quiz analytics.
