from django.contrib import admin
from .models import (UserProfile, Subject, Classroom, Enrollment, Assignment,
                     Form, Question, Response, Answer)

@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "display_name", "student_number", "teacher_number")
    list_filter = ("role",)
    search_fields = ("user__username", "display_name", "student_number", "teacher_number")

class EnrollmentInline(admin.TabularInline):
    model = Enrollment
    extra = 0

@admin.register(Classroom)
class ClassroomAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "academic_year", "homeroom_teacher", "is_active")
    list_filter = ("academic_year", "is_active", "subjects")
    search_fields = ("name", "code")
    filter_horizontal = ("teachers", "subjects")
    inlines = [EnrollmentInline]

@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "code")
    search_fields = ("name", "code")
    filter_horizontal = ("teachers",)

class QuestionInline(admin.TabularInline):
    model = Question
    extra = 0

@admin.register(Form)
class FormAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "classroom", "subject", "is_published", "is_quiz", "updated_at")
    list_filter = ("is_published", "is_quiz", "classroom", "subject")
    search_fields = ("title", "owner__username")
    inlines = [QuestionInline]

@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("title", "classroom", "subject", "created_by", "due_at", "is_published")
    list_filter = ("classroom", "subject", "is_published")
    search_fields = ("title", "classroom__name", "subject__name")

admin.site.register(Enrollment)
admin.site.register(Question)
admin.site.register(Response)
admin.site.register(Answer)
