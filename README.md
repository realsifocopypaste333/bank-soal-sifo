# SIFO Question Bank

A Django-based form and quiz builder inspired by the workflow of Google Forms.

## Features
- Create and manage forms and quizzes.
- Public form links with required questions.
- Question types: short answer, paragraph, multiple choice, checkboxes, dropdown, linear scale, date.
- Reorder questions with position values; edit and delete questions in the admin.
- Collect responses and review submissions in the owner dashboard.
- Quiz answer keys, automatic scoring for objective questions, and response summaries.
- Responsive interface; SQLite by default for local development.

## Quick start
Python 3.11+ recommended.

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000/ and sign in. Create a form, add questions in Django admin at /admin/, then share its public URL.

## Notes
- Set a strong SECRET_KEY and DEBUG=0 in production.
- Configure ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS for deployment.
- Use PostgreSQL for production workloads.
- This initial release is a functional foundation; collaborative editing, file uploads, branching logic, and polished drag-and-drop editing are planned.
