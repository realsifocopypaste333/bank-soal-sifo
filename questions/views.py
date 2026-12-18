from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from .forms import FormEditorForm, QuestionEditorForm, PublicResponseForm, SignupForm
from .models import Answer, Form, Question, Response

def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("dashboard")
    return render(request, "registration/signup.html", {"form": form})

def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "questions/home.html")

@login_required
def dashboard(request):
    forms = Form.objects.filter(owner=request.user).annotate(response_count=Count("responses"))
    return render(request, "questions/dashboard.html", {"forms": forms})

@login_required
def form_create(request):
    form = FormEditorForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.owner = request.user
        obj.save()
        messages.success(request, "Formulir berhasil dibuat.")
        return redirect("form_detail", form_id=obj.pk)
    return render(request, "questions/form_editor.html", {"form": form, "heading": "Buat formulir"})

def owned_form(request, form_id):
    return get_object_or_404(Form, pk=form_id, owner=request.user)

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
    if request.method == "POST":
        form = PublicResponseForm(request.POST, questions=questions)
        if form.is_valid():
            email = request.POST.get("respondent_email", "").strip() if obj.collect_email else ""
            if not obj.allow_multiple_responses and email and obj.responses.filter(respondent_email=email).exists():
                form.add_error(None, "Jawaban dari alamat email ini sudah tercatat.")
            else:
                score = max_score = 0
                with transaction.atomic():
                    response = Response.objects.create(form=obj, respondent_email=email)
                    for question in questions:
                        value = form.cleaned_data.get(f"q_{question.pk}", "")
                        if hasattr(value, "isoformat"):
                            value = value.isoformat()
                        Answer.objects.create(response=response, question=question, value=value)
                        if obj.is_quiz and question.correct_answer is not None:
                            max_score += question.points
                            if str(value) == str(question.correct_answer):
                                score += question.points
                    if obj.is_quiz:
                        response.score, response.max_score = score, max_score
                        response.save(update_fields=["score", "max_score"])
                return redirect("thank_you", public_id=obj.public_id)
    else:
        form = PublicResponseForm(questions=questions)
    return render(request, "questions/public_form.html", {"form_obj": obj, "form": form})

def thank_you(request, public_id):
    return render(request, "questions/thank_you.html")
