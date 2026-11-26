from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('notes', '0010_note_fts_stemming'),
    ]

    operations = [
        migrations.AddField(
            model_name='note',
            name='ai_started_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
