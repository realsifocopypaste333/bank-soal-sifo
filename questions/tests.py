from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from .models import Form, Question, Response, Answer

class FormWorkflowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="tester", password="Strong-pass-123")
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
        self.assertRedirects(response, reverse("thank_you", kwargs={"public_id": self.form.public_id}))
        self.assertEqual(Response.objects.count(), 1)
        self.assertEqual(Answer.objects.get().value, "SIFO")

    def test_unpublished_form_is_hidden(self):
        self.form.is_published = False
        self.form.save()
        response = self.client.get(reverse("public_form", kwargs={"public_id": self.form.public_id}))
        self.assertEqual(response.status_code, 404)
