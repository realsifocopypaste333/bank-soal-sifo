# Generated for richer SIFO assessment controls.
import django.core.validators
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("questions", "0002_education_roles_classes_subjects")]
    operations = [
        migrations.AddField(model_name="form", name="shuffle_questions", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="form", name="show_results", field=models.BooleanField(default=True)),
        migrations.AddField(model_name="form", name="pass_mark", field=models.PositiveSmallIntegerField(default=0, validators=[django.core.validators.MaxValueValidator(100)])),
        migrations.AddField(model_name="question", name="category", field=models.CharField(blank=True, max_length=100)),
        migrations.AddField(model_name="question", name="explanation", field=models.TextField(blank=True)),
        migrations.AddField(model_name="response", name="passed", field=models.BooleanField(blank=True, null=True)),
        migrations.AlterField(model_name="question", name="kind", field=models.CharField(choices=[("short","Jawaban singkat"),("paragraph","Paragraf"),("multiple","Pilihan ganda"),("checkboxes","Kotak centang"),("dropdown","Dropdown"),("scale","Skala linear"),("date","Tanggal"),("true_false","Benar / Salah"),("essay","Esai (dinilai guru)"),("fill_blank","Isian singkat")], default="short", max_length=20)),
    ]
