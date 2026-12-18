from django.contrib import admin
from .models import Form, Question, Response, Answer

class QuestionInline(admin.TabularInline):
    model = Question
    extra = 0

@admin.register(Form)
class FormAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "is_published", "is_quiz", "updated_at")
    list_filter = ("is_published", "is_quiz")
    search_fields = ("title", "owner__username")
    inlines = [QuestionInline]

admin.site.register(Question)
admin.site.register(Response)
admin.site.register(Answer)
