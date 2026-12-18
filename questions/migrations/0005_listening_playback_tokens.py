import django.db.models
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("questions", "0004_listening_passages")]
    operations = [
        migrations.AddField(model_name="listeningplayback", name="active_token", field=models.UUIDField(blank=True, null=True)),
        migrations.AddField(model_name="listeningplayback", name="token_expires_at", field=models.DateTimeField(blank=True, null=True)),
    ]
