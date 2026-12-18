from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
import tempfile
from urllib.parse import parse_qs, urlparse
from django.urls import reverse
from .models import Form, Question, Response, Answer, UserProfile, Classroom, Subject, Enrollment, Assignment, ListeningPassage, ListeningPlayback

User = get_user_model()

class FormWorkflowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="Strong-pass-123")
        self.form = Form.objects.create(owner=self.user, title="Tes", is_published=True)
        self.question = Question.objects.create(form=self.form, title="Nama", kind=Question.Kind.SHORT, required=True)

    def test_dashboard_requires_login(self):
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_public_form_renders(self):
        response = self.client.get(reverse("public_form", kwargs={"public_id": self.form.public_id}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Nama")

    def test_submit_creates_response_and_answer(self):
        response = self.client.post(reverse("public_form", kwargs={"public_id": self.form.public_id}), {f"q_{self.question.pk}": "SIFO"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Response.objects.count(), 1)
        self.assertEqual(Answer.objects.get().value, "SIFO")

    def test_unpublished_form_is_hidden(self):
        self.form.is_published = False
        self.form.save()
        response = self.client.get(reverse("public_form", kwargs={"public_id": self.form.public_id}))
        self.assertEqual(response.status_code, 404)

class EducationAccessTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username="admin", email="admin@example.test", password="Admin-pass-123")
        self.teacher = User.objects.create_user(username="teacher", password="Teacher-pass-123")
        UserProfile.objects.create(user=self.teacher, role=UserProfile.Role.TEACHER)
        self.student = User.objects.create_user(username="student", password="Student-pass-123")
        UserProfile.objects.create(user=self.student, role=UserProfile.Role.STUDENT)
        self.subject = Subject.objects.create(name="Matematika")
        self.classroom = Classroom.objects.create(name="Kelas 7A", code="kelas-7a")
        self.classroom.teachers.add(self.teacher)
        self.classroom.subjects.add(self.subject)
        Enrollment.objects.create(classroom=self.classroom, student=self.student)

    def test_new_signup_role_is_student(self):
        response = self.client.post(reverse("signup"), {"username":"newstudent","email":"new@example.test","password1":"Strong-pass-2026!","password2":"Strong-pass-2026!"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(User.objects.get(username="newstudent").profile.role, UserProfile.Role.STUDENT)

    def test_student_cannot_create_form(self):
        self.client.login(username="student", password="Student-pass-123")
        response = self.client.get(reverse("form_create"))
        self.assertEqual(response.status_code, 403)

    def test_student_sees_only_enrolled_class(self):
        self.client.login(username="student", password="Student-pass-123")
        response = self.client.get(reverse("classroom_list"))
        self.assertContains(response, "Kelas 7A")

    def test_teacher_can_open_assigned_class(self):
        self.client.login(username="teacher", password="Teacher-pass-123")
        response = self.client.get(reverse("classroom_detail", kwargs={"classroom_id":self.classroom.pk}))
        self.assertEqual(response.status_code, 200)

    def test_admin_can_open_admin_panel(self):
        self.client.login(username="admin", password="Admin-pass-123")
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 200)

    def test_admin_can_open_academic_manager(self):
        self.client.login(username="admin", password="Admin-pass-123")
        response = self.client.get(reverse("academic_manage"))
        self.assertEqual(response.status_code, 200)

    def test_student_cannot_open_academic_manager(self):
        self.client.login(username="student", password="Student-pass-123")
        response = self.client.get(reverse("academic_manage"))
        self.assertEqual(response.status_code, 403)

    def test_admin_can_enroll_student(self):
        self.client.login(username="admin", password="Admin-pass-123")
        response = self.client.post(reverse("classroom_enroll", kwargs={"classroom_id": self.classroom.pk}), {"students": [self.student.pk]})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.classroom.students.filter(pk=self.student.pk).exists())

    def test_true_false_question_uses_normalized_auto_grading_and_pass_mark(self):
        form_obj = Form.objects.create(owner=self.teacher, title="True false", is_quiz=True, pass_mark=70, is_published=True)
        required = Question.objects.create(form=form_obj, title="Name", required=True)
        question = Question.objects.create(
            form=form_obj, title="The sky is blue", kind=Question.Kind.TRUE_FALSE,
            correct_answer="true", points=2, explanation="Blue light is scattered in the atmosphere.",
        )
        response = self.client.post(reverse("public_form", kwargs={"public_id": form_obj.public_id}), {
            f"q_{required.pk}": "student",
            f"q_{question.pk}": "true",
        })
        self.assertEqual(response.status_code, 200)
        result = Response.objects.latest("submitted_at")
        self.assertEqual(result.score, 2)
        self.assertEqual(result.max_score, 2)
        self.assertTrue(result.passed)

    def test_checkbox_answers_are_scored_as_unordered_sets(self):
        form_obj = Form.objects.create(owner=self.teacher, title="Checkbox", is_quiz=True, is_published=True)
        required = Question.objects.create(form=form_obj, title="Name", required=True)
        question = Question.objects.create(
            form=form_obj, title="Select correct items", kind=Question.Kind.CHECKBOXES,
            options=["A", "B", "C"], correct_answer=["A", "C"], points=3,
        )
        response = self.client.post(reverse("public_form", kwargs={"public_id": form_obj.public_id}), {
            f"q_{required.pk}": "student",
            f"q_{question.pk}": ["C", "A"],
        })
        self.assertEqual(response.status_code, 200)
        result = Response.objects.latest("submitted_at")
        self.assertEqual(result.score, 3)
        self.assertTrue(result.passed)

    def test_essay_is_not_auto_scored(self):
        form_obj = Form.objects.create(owner=self.teacher, title="Essay", is_quiz=True, is_published=True)
        required = Question.objects.create(form=form_obj, title="Name", required=True)
        question = Question.objects.create(
            form=form_obj, title="Explain", kind=Question.Kind.ESSAY, points=5,
        )
        response = self.client.post(reverse("public_form", kwargs={"public_id": form_obj.public_id}), {
            f"q_{required.pk}": "student",
            f"q_{question.pk}": "My essay",
        })
        self.assertEqual(response.status_code, 200)
        result = Response.objects.latest("submitted_at")
        self.assertEqual(result.max_score, 0)
        self.assertIsNone(result.passed)

    def test_listening_audio_replay_limit_is_enforced_server_side(self):
        listening_form = Form.objects.create(owner=self.teacher, title="English Listening")
        assignment = Assignment.objects.create(
            title="Listening test", classroom=self.classroom, subject=self.subject,
            form=listening_form, created_by=self.teacher, is_published=True, max_attempts=1,
        )
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            passage = ListeningPassage.objects.create(
                form=listening_form, title="At the station", locale="en_GB",
                max_plays=2, created_by=self.teacher,
                audio=SimpleUploadedFile("sample.wav", b"RIFF" + b"0" * 64, content_type="audio/wav"),
            )
            self.client.login(username="student", password="Student-pass-123")
            start_url = reverse("listening_start", kwargs={"assignment_id": assignment.pk, "passage_id": passage.pk})
            first_start = self.client.post(start_url)
            self.assertEqual(first_start.status_code, 200)
            audio_url = first_start.json()["audio_url"]
            first = self.client.get(audio_url)
            self.assertEqual(first.status_code, 200)
            first.close()
            ranged = self.client.get(audio_url, HTTP_RANGE="bytes=0-3")
            self.assertEqual(ranged.status_code, 206)
            ranged.close()
            playback = ListeningPlayback.objects.get(passage=passage, assignment=assignment, student=self.student)
            self.assertEqual(playback.plays, 1)
            token = parse_qs(urlparse(audio_url).query)["token"][0]
            finish_url = reverse("listening_finish", kwargs={"assignment_id": assignment.pk, "passage_id": passage.pk})
            self.assertEqual(self.client.post(finish_url, {"token": token}).status_code, 200)
            self.assertEqual(self.client.get(audio_url).status_code, 403)
            second_start = self.client.post(start_url)
            self.assertEqual(second_start.status_code, 200)
            third_start = self.client.post(start_url)
            self.assertEqual(third_start.status_code, 429)
            playback.refresh_from_db()
            self.assertEqual(playback.plays, 2)

    def test_unenrolled_student_cannot_fetch_listening_audio(self):
        listening_form = Form.objects.create(owner=self.teacher, title="Restricted audio")
        assignment = Assignment.objects.create(
            title="Restricted listening", classroom=self.classroom, subject=self.subject,
            form=listening_form, created_by=self.teacher, is_published=True,
        )
        outsider = User.objects.create_user(username="outsider", password="Outsider-pass-123")
        UserProfile.objects.create(user=outsider, role=UserProfile.Role.STUDENT)
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            passage = ListeningPassage.objects.create(
                form=listening_form, title="Private passage", created_by=self.teacher,
                audio=SimpleUploadedFile("sample.wav", b"RIFF" + b"0" * 64, content_type="audio/wav"),
            )
            self.client.login(username="outsider", password="Outsider-pass-123")
            url = reverse("listening_start", kwargs={"assignment_id": assignment.pk, "passage_id": passage.pk})
            self.assertEqual(self.client.post(url).status_code, 403)
