from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("signup/", views.signup, name="signup"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("classes/", views.classroom_list, name="classroom_list"),
    path("academic/", views.academic_manage, name="academic_manage"),
    path("academic/classes/new/", views.classroom_create, name="classroom_create"),
    path("academic/subjects/new/", views.subject_create, name="subject_create"),
    path("classes/<int:classroom_id>/enroll/", views.classroom_enroll, name="classroom_enroll"),
    path("classes/<int:classroom_id>/", views.classroom_detail, name="classroom_detail"),
    path("assignments/new/", views.assignment_create, name="assignment_create"),
    path("assignments/<int:assignment_id>/", views.assignment_detail, name="assignment_detail"),
    path("assignments/<int:assignment_id>/listening/<int:passage_id>/start/", views.listening_start, name="listening_start"),
    path("assignments/<int:assignment_id>/listening/<int:passage_id>/finish/", views.listening_finish, name="listening_finish"),
    path("assignments/<int:assignment_id>/listening/<int:passage_id>/audio/", views.listening_audio, name="listening_audio"),
    path("forms/new/", views.form_create, name="form_create"),
    path("forms/<int:form_id>/", views.form_detail, name="form_detail"),
    path("forms/<int:form_id>/settings/", views.form_settings, name="form_settings"),
    path("forms/<int:form_id>/questions/new/", views.question_create, name="question_create"),
    path("forms/<int:form_id>/questions/<int:question_id>/edit/", views.question_edit, name="question_edit"),
    path("forms/<int:form_id>/questions/<int:question_id>/delete/", views.question_delete, name="question_delete"),
    path("forms/<int:form_id>/publish/", views.form_publish, name="form_publish"),
    path("forms/<int:form_id>/responses/", views.response_list, name="response_list"),
    path("f/<uuid:public_id>/", views.public_form, name="public_form"),
    path("f/<uuid:public_id>/thanks/", views.thank_you, name="thank_you"),
]
