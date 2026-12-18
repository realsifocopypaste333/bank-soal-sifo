from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, F
from django.http import FileResponse, Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
import random
from .forms import FormEditorForm, QuestionEditorForm, PublicResponseForm, SignupForm, AssignmentEditorForm, ClassroomSetupForm, SubjectSetupForm
from .models import Answer, Form, Question, Response, UserProfile, Classroom, Assignment, Subject, Enrollment, ListeningPassage, ListeningPlayback


def grade_submission(form_obj, response, questions, cleaned_data):
    score = max_score = 0
    for question in questions:
        value = cleaned_data.get(f"q_{question.pk}", "")
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        Answer.objects.create(response=response, question=question, value=value)
        if form_obj.is_quiz and question.correct_answer is not None and question.kind != Question.Kind.ESSAY:
            max_score += question.points
            expected = question.correct_answer
            if isinstance(value, list) or isinstance(expected, list):
                correct = sorted(map(str, value if isinstance(value, list) else [value])) == sorted(map(str, expected if isinstance(expected, list) else [expected]))
            else:
                correct = str(value).strip().casefold() == str(expected).strip().casefold()
            if correct:
                score += question.points
    if form_obj.is_quiz:
        response.score, response.max_score = score, max_score
        response.passed = (score * 100 >= form_obj.pass_mark * max_score) if max_score else None
        response.save(update_fields=["score", "max_score", "passed"])
    return response

def user_role(user):
    if user.is_superuser or user.is_staff:
        return UserProfile.Role.ADMIN
    try:
        return user.profile.role
    except UserProfile.DoesNotExist:
        return UserProfile.Role.STUDENT

def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        UserProfile.objects.get_or_create(user=user, defaults={"role": UserProfile.Role.STUDENT})
        login(request, user)
        return redirect("dashboard")
    return render(request, "registration/signup.html", {"form": form})

def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "questions/home.html")

@login_required
def dashboard(request):
    role = user_role(request.user)
    if role == UserProfile.Role.ADMIN:
        forms = Form.objects.annotate(response_count=Count("responses"))
        classrooms = Classroom.objects.all()
        assignments = Assignment.objects.all()
    elif role == UserProfile.Role.TEACHER:
        forms = Form.objects.filter(owner=request.user).annotate(response_count=Count("responses"))
        classrooms = Classroom.objects.filter(teachers=request.user) | Classroom.objects.filter(homeroom_teacher=request.user)
        assignments = Assignment.objects.filter(created_by=request.user)
    else:
        forms = Form.objects.none()
        classrooms = Classroom.objects.filter(enrollments__student=request.user, enrollments__is_active=True).distinct()
        assignments = Assignment.objects.filter(classroom__in=classrooms, is_published=True)
    return render(request, "questions/dashboard.html", {"forms": forms, "role": role, "classrooms": classrooms.distinct(), "assignments": assignments})

@login_required
def classroom_list(request):
    role = user_role(request.user)
    if role == UserProfile.Role.ADMIN:
        classrooms = Classroom.objects.all()
    elif role == UserProfile.Role.TEACHER:
        classrooms = Classroom.objects.filter(teachers=request.user) | Classroom.objects.filter(homeroom_teacher=request.user)
    else:
        classrooms = Classroom.objects.filter(enrollments__student=request.user, enrollments__is_active=True)
    return render(request, "questions/classrooms.html", {"classrooms": classrooms.distinct(), "role": role})

@login_required
def classroom_detail(request, classroom_id):
    classroom = get_object_or_404(Classroom, pk=classroom_id)
    role = user_role(request.user)
    allowed = role == UserProfile.Role.ADMIN or classroom.teachers.filter(pk=request.user.pk).exists() or classroom.homeroom_teacher_id == request.user.pk or classroom.enrollments.filter(student=request.user, is_active=True).exists()
    if not allowed:
        return HttpResponseForbidden("Anda tidak memiliki akses ke kelas ini.")
    assignments = classroom.assignments.all()
    if role == UserProfile.Role.STUDENT:
        assignments = assignments.filter(is_published=True)
    from django.contrib.auth import get_user_model
    available_students = get_user_model().objects.filter(profile__role=UserProfile.Role.STUDENT).exclude(pk__in=classroom.students.values_list("pk", flat=True)) if role == UserProfile.Role.ADMIN else []
    return render(request, "questions/classroom_detail.html", {"classroom": classroom, "assignments": assignments, "role": role, "available_students": available_students})

@login_required
def assignment_create(request):
    if user_role(request.user) not in (UserProfile.Role.ADMIN, UserProfile.Role.TEACHER):
        return HttpResponseForbidden("Hanya guru atau admin yang dapat membuat tugas.")
    form = AssignmentEditorForm(request.POST or None)
    if user_role(request.user) == UserProfile.Role.TEACHER:
        allowed = Classroom.objects.filter(teachers=request.user) | Classroom.objects.filter(homeroom_teacher=request.user)
        form.fields["classroom"].queryset = allowed.distinct()
        form.fields["subject"].queryset = form.fields["subject"].queryset.filter(teachers=request.user)
        form.fields["form"].queryset = Form.objects.filter(owner=request.user)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.created_by = request.user
        if user_role(request.user) == UserProfile.Role.TEACHER and not obj.classroom.teachers.filter(pk=request.user.pk).exists() and obj.classroom.homeroom_teacher_id != request.user.pk:
            return HttpResponseForbidden("Kelas ini bukan kelas yang Anda ajar.")
        obj.save()
        messages.success(request, "Tugas berhasil dibuat.")
        return redirect("classroom_detail", classroom_id=obj.classroom_id)
    return render(request, "questions/assignment_editor.html", {"form": form})

@login_required
def assignment_detail(request, assignment_id):
    assignment = get_object_or_404(Assignment, pk=assignment_id)
    role = user_role(request.user)
    if role == UserProfile.Role.STUDENT:
        if not assignment.is_published:
            raise Http404
        if not assignment.classroom.enrollments.filter(student=request.user, is_active=True).exists():
            return HttpResponseForbidden("Anda bukan anggota kelas ini.")
    elif role == UserProfile.Role.TEACHER and assignment.created_by_id != request.user.pk and not assignment.classroom.teachers.filter(pk=request.user.pk).exists() and assignment.classroom.homeroom_teacher_id != request.user.pk:
        return HttpResponseForbidden("Anda tidak memiliki akses ke tugas ini.")
    if assignment.available_from and timezone.now() < assignment.available_from:
        return HttpResponseForbidden("Tugas belum tersedia.")
    if role != UserProfile.Role.STUDENT:
        return render(request, "questions/assignment_detail.html", {"assignment": assignment, "responses": assignment.submissions.select_related("respondent")})
    previous = assignment.submissions.filter(respondent=request.user).count()
    if previous >= assignment.max_attempts:
        return render(request, "questions/assignment_closed.html", {"assignment": assignment, "attempts": previous})
    if assignment.due_at and timezone.now() > assignment.due_at:
        return render(request, "questions/assignment_closed.html", {"assignment": assignment, "attempts": previous})
    questions = list(assignment.form.questions.all())
    if assignment.form.shuffle_questions:
        random.SystemRandom().shuffle(questions)
    form = PublicResponseForm(request.POST or None, questions=questions)
    if request.method == "POST" and form.is_valid():
        score = max_score = 0
        with transaction.atomic():
            response = Response.objects.create(form=assignment.form, assignment=assignment, respondent=request.user, respondent_email=request.user.email)
            grade_submission(assignment.form, response, questions, form.cleaned_data)
        return render(request, "questions/assignment_submitted.html", {"assignment": assignment, "response": response, "show_results": assignment.form.show_results, "listening_passage": assignment.form.listening_passages.prefetch_related("segments").first()})
    passage = assignment.form.listening_passages.prefetch_related("segments").first()
    return render(request, "questions/assignment_take.html", {"assignment": assignment, "form": form, "attempts_left": assignment.max_attempts - previous, "listening_passage": passage})


@login_required
def listening_audio(request, assignment_id, passage_id):
    assignment = get_object_or_404(Assignment, pk=assignment_id, is_published=True)
    role = user_role(request.user)
    if role == UserProfile.Role.STUDENT:
        if not assignment.classroom.enrollments.filter(student=request.user, is_active=True).exists():
            return HttpResponseForbidden("Anda bukan anggota kelas ini.")
        if assignment.available_from and timezone.now() < assignment.available_from:
            return HttpResponseForbidden("Tugas belum tersedia.")
        if assignment.due_at and timezone.now() > assignment.due_at:
            return HttpResponseForbidden("Tugas sudah ditutup.")
    elif role == UserProfile.Role.TEACHER:
        if assignment.created_by_id != request.user.pk and not assignment.classroom.teachers.filter(pk=request.user.pk).exists() and assignment.classroom.homeroom_teacher_id != request.user.pk:
            return HttpResponseForbidden("Anda tidak memiliki akses ke tugas ini.")
    passage = get_object_or_404(ListeningPassage, pk=passage_id, form=assignment.form)
    if not passage.audio:
        raise Http404("Audio listening belum dibuat.")
    if role == UserProfile.Role.STUDENT:
        playback, _ = ListeningPlayback.objects.get_or_create(passage=passage, assignment=assignment, student=request.user)
        updated = ListeningPlayback.objects.filter(pk=playback.pk, plays__lt=passage.max_plays).update(plays=F("plays") + 1, last_played_at=timezone.now())
        if not updated:
            return HttpResponse("Batas pemutaran audio telah tercapai.", status=429)
    response = FileResponse(passage.audio.open("rb"), content_type="audio/wav")
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response

@login_required
def form_create(request):
    if user_role(request.user) == UserProfile.Role.STUDENT:
        return HttpResponseForbidden("Siswa tidak dapat membuat formulir.")
    form = FormEditorForm(request.POST or None)
    if user_role(request.user) == UserProfile.Role.TEACHER:
        form.fields["classroom"].queryset = (Classroom.objects.filter(teachers=request.user) | Classroom.objects.filter(homeroom_teacher=request.user)).distinct()
        form.fields["subject"].queryset = form.fields["subject"].queryset.filter(teachers=request.user)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.owner = request.user
        obj.save()
        messages.success(request, "Formulir berhasil dibuat.")
        return redirect("form_detail", form_id=obj.pk)
    return render(request, "questions/form_editor.html", {"form": form, "heading": "Buat formulir"})

def owned_form(request, form_id):
    obj = get_object_or_404(Form, pk=form_id)
    if user_role(request.user) != UserProfile.Role.ADMIN and obj.owner_id != request.user.pk:
        raise Http404
    return obj

@login_required
def form_detail(request, form_id):
    obj = owned_form(request, form_id)
    return render(request, "questions/form_detail.html", {"form_obj": obj, "questions": obj.questions.all()})

@login_required
def form_settings(request, form_id):
    obj = owned_form(request, form_id)
    form = FormEditorForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Pengaturan disimpan.")
        return redirect("form_detail", form_id=obj.pk)
    return render(request, "questions/form_editor.html", {"form": form, "heading": "Pengaturan formulir"})

@login_required
def question_create(request, form_id):
    obj = owned_form(request, form_id)
    form = QuestionEditorForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        question = form.save(commit=False)
        question.form = obj
        question.save()
        return redirect("form_detail", form_id=obj.pk)
    return render(request, "questions/question_editor.html", {"form": form, "form_obj": obj, "heading": "Tambah pertanyaan"})

@login_required
def question_edit(request, form_id, question_id):
    obj = owned_form(request, form_id)
    question = get_object_or_404(Question, pk=question_id, form=obj)
    form = QuestionEditorForm(request.POST or None, instance=question)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("form_detail", form_id=obj.pk)
    return render(request, "questions/question_editor.html", {"form": form, "form_obj": obj, "heading": "Edit pertanyaan"})

@login_required
@require_POST
def question_delete(request, form_id, question_id):
    obj = owned_form(request, form_id)
    get_object_or_404(Question, pk=question_id, form=obj).delete()
    messages.success(request, "Pertanyaan dihapus.")
    return redirect("form_detail", form_id=obj.pk)

@login_required
@require_POST
def form_publish(request, form_id):
    obj = owned_form(request, form_id)
    if not obj.questions.exists():
        messages.error(request, "Tambahkan setidaknya satu pertanyaan sebelum menerbitkan.")
    else:
        obj.is_published = not obj.is_published
        obj.save(update_fields=["is_published", "updated_at"])
        messages.success(request, "Status publikasi diperbarui.")
    return redirect("form_detail", form_id=obj.pk)

@login_required
def response_list(request, form_id):
    obj = owned_form(request, form_id)
    responses = obj.responses.prefetch_related("answers__question")
    return render(request, "questions/responses.html", {"form_obj": obj, "responses": responses})

def public_form(request, public_id):
    obj = get_object_or_404(Form, public_id=public_id, is_published=True)
    questions = list(obj.questions.all())
    if obj.shuffle_questions:
        random.SystemRandom().shuffle(questions)
    if request.method == "POST":
        form = PublicResponseForm(request.POST, questions=questions)
        if form.is_valid():
            email = request.POST.get("respondent_email", "").strip() if obj.collect_email else ""
            if not obj.allow_multiple_responses and email and obj.responses.filter(respondent_email=email).exists():
                form.add_error(None, "Jawaban dari alamat email ini sudah tercatat.")
            else:
                score = max_score = 0
                with transaction.atomic():
                    response = Response.objects.create(form=obj, respondent=request.user if request.user.is_authenticated else None, respondent_email=email)
                    grade_submission(obj, response, questions, form.cleaned_data)
                return render(request, "questions/public_submitted.html", {"form_obj": obj, "response": response, "show_results": obj.show_results})
    else:
        form = PublicResponseForm(questions=questions)
    return render(request, "questions/public_form.html", {"form_obj": obj, "form": form})

def thank_you(request, public_id):
    return render(request, "questions/thank_you.html")

@login_required
def academic_manage(request):
    if user_role(request.user) != UserProfile.Role.ADMIN:
        return HttpResponseForbidden("Hanya administrator yang dapat mengelola data akademik.")
    return render(request, "questions/academic_manage.html", {
        "classrooms": Classroom.objects.all(),
        "subjects": Subject.objects.all(),
    })

@login_required
def classroom_create(request):
    if user_role(request.user) != UserProfile.Role.ADMIN:
        return HttpResponseForbidden("Hanya administrator yang dapat membuat kelas.")
    form = ClassroomSetupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        classroom = form.save()
        messages.success(request, "Kelas berhasil dibuat.")
        return redirect("classroom_detail", classroom_id=classroom.pk)
    return render(request, "questions/academic_editor.html", {"form": form, "heading": "Buat kelas"})

@login_required
def subject_create(request):
    if user_role(request.user) != UserProfile.Role.ADMIN:
        return HttpResponseForbidden("Hanya administrator yang dapat membuat mata pelajaran.")
    form = SubjectSetupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        subject = form.save()
        messages.success(request, "Mata pelajaran berhasil dibuat.")
        return redirect("academic_manage")
    return render(request, "questions/academic_editor.html", {"form": form, "heading": "Buat mata pelajaran"})

@login_required
@require_POST
def classroom_enroll(request, classroom_id):
    if user_role(request.user) != UserProfile.Role.ADMIN:
        return HttpResponseForbidden("Hanya administrator yang dapat mendaftarkan siswa.")
    classroom = get_object_or_404(Classroom, pk=classroom_id)
    from django.contrib.auth import get_user_model
    student_ids = request.POST.getlist("students")
    students = get_user_model().objects.filter(pk__in=student_ids, profile__role=UserProfile.Role.STUDENT)
    added = 0
    for student in students:
        _, created = Enrollment.objects.get_or_create(classroom=classroom, student=student)
        added += int(created)
    messages.success(request, f"{added} siswa berhasil ditambahkan ke kelas.")
    return redirect("classroom_detail", classroom_id=classroom.pk)
