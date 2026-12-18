import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [
        ("questions", "0003_assessment_features"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="ListeningPassage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=200)),
                ("locale", models.CharField(default="en_US", max_length=16)),
                ("transcript_visibility", models.CharField(choices=[("never","Tidak pernah ditampilkan"),("after_submission","Setelah mengumpulkan jawaban"),("always","Selalu ditampilkan")], default="after_submission", max_length=20)),
                ("max_plays", models.PositiveSmallIntegerField(default=2, validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(20)])),
                ("audio", models.FileField(blank=True, upload_to="listening/generated/")),
                ("audio_sha256", models.CharField(blank=True, max_length=64)),
                ("generated_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="listening_passages", to=settings.AUTH_USER_MODEL)),
                ("form", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="listening_passages", to="questions.form")),
            ],
            options={"ordering":["id"]},
        ),
        migrations.CreateModel(
            name="ListeningSegment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("position", models.PositiveIntegerField(default=0)),
                ("speaker_label", models.CharField(default="Narrator", max_length=80)),
                ("text", models.TextField()),
                ("voice_model", models.CharField(help_text="Nama file .onnx relatif ke folder model Piper lokal", max_length=240)),
                ("length_scale", models.DecimalField(decimal_places=2, default=1.0, max_digits=3, validators=[django.core.validators.MinValueValidator(0.5), django.core.validators.MaxValueValidator(2.0)])),
                ("pause_after_ms", models.PositiveSmallIntegerField(default=350, validators=[django.core.validators.MaxValueValidator(5000)])),
                ("passage", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="segments", to="questions.listeningpassage")),
            ],
            options={"ordering":["position","id"]},
        ),
        migrations.CreateModel(
            name="ListeningPlayback",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("plays", models.PositiveSmallIntegerField(default=0)),
                ("last_played_at", models.DateTimeField(blank=True, null=True)),
                ("assignment", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="listening_playbacks", to="questions.assignment")),
                ("passage", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="playbacks", to="questions.listeningpassage")),
                ("student", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="listening_playbacks", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddConstraint(model_name="listeningplayback", constraint=models.UniqueConstraint(fields=("passage","assignment","student"), name="unique_listening_playback")),
    ]
