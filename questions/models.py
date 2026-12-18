import uuid
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

class UserProfile(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        TEACHER = "teacher", "Guru"
        STUDENT = "student", "Siswa"
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    display_name = models.CharField(max_length=150, blank=True)
    student_number = models.CharField(max_length=40, blank=True)
    teacher_number = models.CharField(max_length=40, blank=True)
    def __str__(self): return f"{self.user.username} ({self.get_role_display()})"

class Subject(models.Model):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=20, blank=True)
    description = models.TextField(blank=True)
    teachers = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="teaching_subjects")
    def __str__(self): return self.name

class Classroom(models.Model):
    name = models.CharField(max_length=120)
    code = models.SlugField(max_length=40, unique=True)
    academic_year = models.CharField(max_length=20, blank=True)
    description = models.TextField(blank=True)
    homeroom_teacher = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="homeroom_classes")
    teachers = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="taught_classrooms")
    subjects = models.ManyToManyField(Subject, blank=True, related_name="classrooms")
    students = models.ManyToManyField(settings.AUTH_USER_MODEL, through="Enrollment", related_name="enrolled_classrooms", blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return f"{self.name} ({self.academic_year})" if self.academic_year else self.name

class Enrollment(models.Model):
    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name="enrollments")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="class_enrollments")
    joined_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["classroom", "student"], name="unique_classroom_student")]
    def __str__(self): return f"{self.student} - {self.classroom}"

class Form(models.Model):
    title = models.CharField(max_length=200, default="Formulir tanpa judul")
    description = models.TextField(blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="question_forms")
    classroom = models.ForeignKey(Classroom, null=True, blank=True, on_delete=models.SET_NULL, related_name="forms")
    subject = models.ForeignKey(Subject, null=True, blank=True, on_delete=models.SET_NULL, related_name="forms")
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    is_published = models.BooleanField(default=False)
    is_quiz = models.BooleanField(default=False)
    collect_email = models.BooleanField(default=False)
    allow_multiple_responses = models.BooleanField(default=True)
    shuffle_questions = models.BooleanField(default=False)
    show_results = models.BooleanField(default=True)
    pass_mark = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(100)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta: ordering = ["-updated_at"]
    def __str__(self): return self.title
    def get_public_url(self): return reverse("public_form", kwargs={"public_id": self.public_id})

class Question(models.Model):
    class Kind(models.TextChoices):
        SHORT = "short", "Jawaban singkat"
        PARAGRAPH = "paragraph", "Paragraf"
        MULTIPLE = "multiple", "Pilihan ganda"
        CHECKBOXES = "checkboxes", "Kotak centang"
        DROPDOWN = "dropdown", "Dropdown"
        SCALE = "scale", "Skala linear"
        DATE = "date", "Tanggal"
        TRUE_FALSE = "true_false", "Benar / Salah"
        ESSAY = "essay", "Esai (dinilai guru)"
        FILL_BLANK = "fill_blank", "Isian singkat"
    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name="questions")
    title = models.CharField(max_length=500)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.SHORT)
    description = models.CharField(max_length=500, blank=True)
    category = models.CharField(max_length=100, blank=True)
    explanation = models.TextField(blank=True)
    options = models.JSONField(default=list, blank=True)
    required = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    points = models.PositiveIntegerField(default=1)
    correct_answer = models.JSONField(null=True, blank=True)
    class Meta: ordering = ["position", "id"]
    def __str__(self): return self.title

class Assignment(models.Model):
    title = models.CharField(max_length=200)
    instructions = models.TextField(blank=True)
    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name="assignments")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="assignments")
    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name="assignments")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="created_assignments")
    due_at = models.DateTimeField(null=True, blank=True)
    available_from = models.DateTimeField(null=True, blank=True)
    is_published = models.BooleanField(default=False)
    max_attempts = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.title

class Response(models.Model):
    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name="responses")
    assignment = models.ForeignKey(Assignment, null=True, blank=True, on_delete=models.SET_NULL, related_name="submissions")
    respondent = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="form_responses")
    respondent_email = models.EmailField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    score = models.PositiveIntegerField(null=True, blank=True)
    max_score = models.PositiveIntegerField(null=True, blank=True)
    passed = models.BooleanField(null=True, blank=True)
    class Meta: ordering = ["-submitted_at"]

class Answer(models.Model):
    response = models.ForeignKey(Response, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="answers")
    value = models.JSONField(blank=True, default=str)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["response", "question"], name="unique_response_question")]


class ListeningPassage(models.Model):
    class TranscriptVisibility(models.TextChoices):
        NEVER = "never", "Tidak pernah ditampilkan"
        AFTER_SUBMISSION = "after_submission", "Setelah mengumpulkan jawaban"
        ALWAYS = "always", "Selalu ditampilkan"
    form = models.ForeignKey(Form, on_delete=models.CASCADE, related_name="listening_passages")
    title = models.CharField(max_length=200)
    locale = models.CharField(max_length=16, default="en_US")
    transcript_visibility = models.CharField(max_length=20, choices=TranscriptVisibility.choices, default=TranscriptVisibility.AFTER_SUBMISSION)
    max_plays = models.PositiveSmallIntegerField(default=2, validators=[MinValueValidator(1), MaxValueValidator(20)])
    audio = models.FileField(upload_to="listening/generated/", blank=True)
    audio_sha256 = models.CharField(max_length=64, blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="listening_passages")
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["id"]
    def __str__(self): return self.title

class ListeningSegment(models.Model):
    passage = models.ForeignKey(ListeningPassage, on_delete=models.CASCADE, related_name="segments")
    position = models.PositiveIntegerField(default=0)
    speaker_label = models.CharField(max_length=80, default="Narrator")
    text = models.TextField()
    voice_model = models.CharField(max_length=240, help_text="Nama file .onnx relatif ke folder model Piper lokal")
    length_scale = models.DecimalField(max_digits=3, decimal_places=2, default=1.00, validators=[MinValueValidator(0.50), MaxValueValidator(2.00)])
    pause_after_ms = models.PositiveSmallIntegerField(default=350, validators=[MaxValueValidator(5000)])
    class Meta:
        ordering = ["position", "id"]
    def __str__(self): return f"{self.speaker_label}: {self.text[:60]}"

class ListeningPlayback(models.Model):
    passage = models.ForeignKey(ListeningPassage, on_delete=models.CASCADE, related_name="playbacks")
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="listening_playbacks")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="listening_playbacks")
    plays = models.PositiveSmallIntegerField(default=0)
    active_token = models.UUIDField(null=True, blank=True)
    token_expires_at = models.DateTimeField(null=True, blank=True)
    last_played_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["passage", "assignment", "student"], name="unique_listening_playback")]
