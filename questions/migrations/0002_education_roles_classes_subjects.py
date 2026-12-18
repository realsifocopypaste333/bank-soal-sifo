import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [
        ("questions", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(name="UserProfile", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("role", models.CharField(choices=[("admin","Administrator"),("teacher","Guru"),("student","Siswa")], default="student", max_length=20)),
            ("display_name", models.CharField(blank=True, max_length=150)),
            ("student_number", models.CharField(blank=True, max_length=40)),
            ("teacher_number", models.CharField(blank=True, max_length=40)),
            ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="profile", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="Subject", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=120, unique=True)),
            ("code", models.CharField(blank=True, max_length=20)),
            ("description", models.TextField(blank=True)),
            ("teachers", models.ManyToManyField(blank=True, related_name="teaching_subjects", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="Classroom", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=120)),
            ("code", models.SlugField(max_length=40, unique=True)),
            ("academic_year", models.CharField(blank=True, max_length=20)),
            ("description", models.TextField(blank=True)),
            ("is_active", models.BooleanField(default=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("homeroom_teacher", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="homeroom_classes", to=settings.AUTH_USER_MODEL)),
            ("subjects", models.ManyToManyField(blank=True, related_name="classrooms", to="questions.subject")),
            ("teachers", models.ManyToManyField(blank=True, related_name="taught_classrooms", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="Enrollment", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("joined_at", models.DateTimeField(auto_now_add=True)),
            ("is_active", models.BooleanField(default=True)),
            ("classroom", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="enrollments", to="questions.classroom")),
            ("student", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="class_enrollments", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.AddField(model_name="classroom", name="students", field=models.ManyToManyField(blank=True, related_name="enrolled_classrooms", through="questions.Enrollment", to=settings.AUTH_USER_MODEL)),
        migrations.AddConstraint(model_name="enrollment", constraint=models.UniqueConstraint(fields=("classroom","student"), name="unique_classroom_student")),
        migrations.CreateModel(name="Assignment", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("title", models.CharField(max_length=200)),
            ("instructions", models.TextField(blank=True)),
            ("due_at", models.DateTimeField(blank=True, null=True)),
            ("available_from", models.DateTimeField(blank=True, null=True)),
            ("is_published", models.BooleanField(default=False)),
            ("max_attempts", models.PositiveSmallIntegerField(default=1)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("classroom", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="assignments", to="questions.classroom")),
            ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="created_assignments", to=settings.AUTH_USER_MODEL)),
            ("form", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="assignments", to="questions.form")),
            ("subject", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assignments", to="questions.subject")),
        ]),
        migrations.AddField(model_name="form", name="classroom", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="forms", to="questions.classroom")),
        migrations.AddField(model_name="form", name="subject", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="forms", to="questions.subject")),
        migrations.AddField(model_name="response", name="assignment", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="submissions", to="questions.assignment")),
        migrations.AddField(model_name="response", name="respondent", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="form_responses", to=settings.AUTH_USER_MODEL)),
    ]
