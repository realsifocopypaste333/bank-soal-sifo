import uuid
from django.conf import settings
from django.db import models
from django.urls import reverse

class Form(models.Model):
    title = models.CharField(max_length=200, default="Formulir tanpa judul")
    description = models.TextField(blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="question_forms")
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    is_published = models.BooleanField(default=False)
    is_quiz = models.BooleanField(default=False)
    collect_email = models.BooleanField(default=False)
    allow_multiple_responses = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.title

    def get_public_url(self):
        return reverse("public_form", kwargs={"public_id": self.public_id})

class Question(models.Model):
    class Kind(models.TextChoices):
        SHORT = "short", "Jawaban singkat"
        PARAGRAPH = "paragraph", "Paragraf"
        MULTIPLE = "multiple", "Pilihan ganda"
        CHECKBOXES = "checkboxes", "Kotak centang"
        DROPDOWN = "dropdown", "Dropdown"
        SCALE = "scale", "Skala linear"
        DATE = "date", "Tanggal"

    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name="questions")
    title = models.CharField(max_length=500)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.SHORT)
    description = models.CharField(max_length=500, blank=True)
    options = models.JSONField(default=list, blank=True)
    required = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    points = models.PositiveIntegerField(default=1)
    correct_answer = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.title

class Response(models.Model):
    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name="responses")
    respondent_email = models.EmailField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    score = models.PositiveIntegerField(null=True, blank=True)
    max_score = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at"]

class Answer(models.Model):
    response = models.ForeignKey(Response, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="answers")
    value = models.JSONField(blank=True, default=str)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["response", "question"], name="unique_response_question")]
