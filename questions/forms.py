from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import get_user_model
from .models import Form, Question, Classroom, Subject, Assignment

class SignupForm(UserCreationForm):
    email = forms.EmailField(required=True)
    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")

class FormEditorForm(forms.ModelForm):
    class Meta:
        model = Form
        fields = ["title", "description", "classroom", "subject", "is_quiz", "collect_email", "allow_multiple_responses", "shuffle_questions", "show_results", "pass_mark"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}), "pass_mark": forms.NumberInput(attrs={"min": 0, "max": 100})}

class QuestionEditorForm(forms.ModelForm):
    options_text = forms.CharField(required=False, label="Pilihan (satu pilihan per baris)", widget=forms.Textarea(attrs={"rows": 4, "placeholder": "Pilihan A\nPilihan B\nPilihan C"}))
    correct_answer_text = forms.CharField(required=False, label="Jawaban benar (untuk kotak centang, satu jawaban per baris)")
    class Meta:
        model = Question
        fields = ["title", "description", "category", "explanation", "kind", "required", "position", "points"]
        widgets = {"explanation": forms.Textarea(attrs={"rows": 3})}
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["options_text"].initial = "\\n".join(self.instance.options or [])
            answer = self.instance.correct_answer
            if answer is not None:
                self.fields["correct_answer_text"].initial = "\\n".join(answer) if isinstance(answer, list) else str(answer)
    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("kind")
        options = [line.strip() for line in (cleaned.get("options_text") or "").splitlines() if line.strip()]
        answer_lines = [line.strip() for line in (cleaned.get("correct_answer_text") or "").splitlines() if line.strip()]
        if kind in (Question.Kind.MULTIPLE, Question.Kind.DROPDOWN, Question.Kind.CHECKBOXES) and len(options) < 2:
            self.add_error("options_text", "Tambahkan setidaknya dua pilihan.")
        if kind == Question.Kind.TRUE_FALSE and answer_lines and answer_lines[0].lower() not in ("true", "false", "benar", "salah"):
            self.add_error("correct_answer_text", "Jawaban benar/salah harus true atau false.")
        if kind in (Question.Kind.MULTIPLE, Question.Kind.DROPDOWN) and answer_lines and answer_lines[0] not in options:
            self.add_error("correct_answer_text", "Jawaban benar harus sama dengan salah satu pilihan.")
        if kind == Question.Kind.CHECKBOXES and any(answer not in options for answer in answer_lines):
            self.add_error("correct_answer_text", "Semua jawaban benar harus berasal dari pilihan yang tersedia.")
        return cleaned
    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.options = [line.strip() for line in self.cleaned_data["options_text"].splitlines() if line.strip()]
        answers = [line.strip() for line in self.cleaned_data["correct_answer_text"].splitlines() if line.strip()]
        obj.correct_answer = answers if obj.kind == Question.Kind.CHECKBOXES and answers else (answers[0] if answers else None)
        if commit: obj.save()
        return obj

class ClassroomSetupForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        teacher_users = get_user_model().objects.filter(profile__role="teacher")
        self.fields["homeroom_teacher"].queryset = teacher_users
        self.fields["teachers"].queryset = teacher_users
    class Meta:
        model = Classroom
        fields = ["name", "code", "academic_year", "description", "homeroom_teacher", "teachers", "subjects", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

class SubjectSetupForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["teachers"].queryset = get_user_model().objects.filter(profile__role="teacher")
    class Meta:
        model = Subject
        fields = ["name", "code", "description", "teachers"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

class AssignmentEditorForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ["title", "instructions", "classroom", "subject", "form", "available_from", "due_at", "max_attempts", "is_published"]
        widgets = {"available_from": forms.DateTimeInput(attrs={"type": "datetime-local"}), "due_at": forms.DateTimeInput(attrs={"type": "datetime-local"})}
    def clean(self):
        cleaned = super().clean()
        classroom, subject, form_obj = cleaned.get("classroom"), cleaned.get("subject"), cleaned.get("form")
        if classroom and subject and not classroom.subjects.filter(pk=subject.pk).exists():
            self.add_error("subject", "Mata pelajaran ini belum ditambahkan ke kelas yang dipilih.")
        if form_obj and classroom and form_obj.classroom_id and form_obj.classroom_id != classroom.pk:
            self.add_error("form", "Formulir ini terhubung ke kelas lain.")
        if form_obj and subject and form_obj.subject_id and form_obj.subject_id != subject.pk:
            self.add_error("form", "Formulir ini terhubung ke mata pelajaran lain.")
        return cleaned

class PublicResponseForm(forms.Form):
    def __init__(self, *args, questions, **kwargs):
        super().__init__(*args, **kwargs)
        for question in questions:
            common = {"required": question.required, "label": question.title, "help_text": question.description}
            name = f"q_{question.pk}"
            if question.kind in (Question.Kind.SHORT, Question.Kind.FILL_BLANK):
                field = forms.CharField(max_length=2000, widget=forms.TextInput(attrs={"placeholder": "Jawaban Anda"}), **common)
            elif question.kind in (Question.Kind.PARAGRAPH, Question.Kind.ESSAY):
                field = forms.CharField(max_length=10000, widget=forms.Textarea(attrs={"rows": 5, "placeholder": "Tulis jawaban Anda"}), **common)
            elif question.kind == Question.Kind.TRUE_FALSE:
                field = forms.ChoiceField(choices=[("true", "Benar"), ("false", "Salah")], widget=forms.RadioSelect, **common)
            elif question.kind in (Question.Kind.MULTIPLE, Question.Kind.DROPDOWN):
                choices = [(v, v) for v in question.options]
                field = forms.ChoiceField(choices=choices, widget=forms.RadioSelect if question.kind == Question.Kind.MULTIPLE else forms.Select, **common)
            elif question.kind == Question.Kind.CHECKBOXES:
                field = forms.MultipleChoiceField(choices=[(v, v) for v in question.options], widget=forms.CheckboxSelectMultiple, **common)
            elif question.kind == Question.Kind.SCALE:
                field = forms.ChoiceField(choices=[(str(i), str(i)) for i in range(1, 6)], widget=forms.RadioSelect, **common)
            else:
                field = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), **common)
            self.fields[name] = field
