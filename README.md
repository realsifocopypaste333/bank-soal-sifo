# SIFO Education Forms & LMS

A Django education platform foundation combining Google Forms-style form and quiz building with classroom workflows.

## User roles
- **Administrator:** manages user profiles and roles, teachers, students, classrooms, subjects, enrollments, forms, assignments and submissions through Django admin.
- **Teacher:** sees assigned classes, creates forms/quizzes, prepares class assignments, sets availability and deadlines, and reviews submissions.
- **Student:** sees only enrolled classes and published assignments, submits answers, and views automatic quiz scores.

New self-registered accounts are always students. Administrators assign teacher/admin roles and class memberships. Superusers and Django staff accounts are treated as administrators.

## Education features in this release
- Classroom records with class code, academic year, homeroom teacher, teaching staff, subjects and student enrollment.
- Subject catalogue with assigned teachers.
- Unique class/student enrollment records.
- Forms associated with a classroom and subject.
- Assignments connected to a class, subject and form/quiz.
- Assignment publication, availability date, deadline and attempt limit.
- Student assignment submissions linked to their account.
- Automatic scoring for objective quiz answers.
- Role-aware dashboards and access checks for classroom and assignment pages.
- Django admin management for all education data.

## Form and quiz features
- Shareable published form URLs.
- Short answer, paragraph, multiple choice, checkbox, dropdown, linear scale and date questions.
- Required questions, options, point values and answer keys.
- Response review and basic quiz score display.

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

Open http://127.0.0.1:8000/ and register a student account. The administrator should use the Django admin at /admin/ to create user profiles, assign teacher roles, create subjects and classrooms, assign teachers, and enroll students.

Run checks:
```bash
python manage.py check
python manage.py test
```

## Production requirements
- Set a secure random SECRET_KEY and DEBUG=0.
- Configure ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS.
- Use PostgreSQL and a production WSGI/ASGI server.
- Configure HTTPS, secure cookies, email delivery, backups, privacy/retention policy, rate limits and audit logging.
- Review school data protection and student privacy before deployment.

## Professional roadmap
Drag-and-drop form editing, question banks, conditional sections, file uploads, timed exams, randomized question pools, manual grading, rubric scoring, CSV/XLSX/PDF exports, charts, attendance, announcements, class discussion, grading book, parent/guardian access, notifications and multi-school tenancy.

This repository currently provides the functional foundation and core role/class/subject/assignment models. It should not be described as feature-complete or production-ready until automated CI and deployment acceptance tests pass.
